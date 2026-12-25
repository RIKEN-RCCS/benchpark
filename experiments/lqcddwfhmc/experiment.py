# Copyright 2023 Lawrence Livermore National Security, LLC and other
# Benchpark Project Developers. See the top-level COPYRIGHT file for details.
#
# SPDX-License-Identifier: Apache-2.0

from benchpark.directives import maintainers, variant
from benchpark.error import BenchparkError
from benchpark.experiment import Experiment
from benchpark.programming_model import ProgrammingModel, ProgrammingModelType
from benchpark.scaling import Scaling, ScalingMode


class Lqcddwfhmc(
    Experiment,
    ProgrammingModel(
        ProgrammingModelType.Mpionly,
        ProgrammingModelType.Openmp,
        ProgrammingModelType.Cuda,
    ),
    Scaling(ScalingMode.Strong, ScalingMode.Weak, ScalingMode.Throughput),
):
    variant(
        "workload",
        default="hmc",
        values=("hmc",),
        description="2+1 flavor HMC with domain-wall fermions",
    )

    variant(
        "version",
        default="main",
        values=("main", "latest"),
        description="app version",
    )

    variant(
        "device_arch",
        default="auto",
        values=(
            "auto",
            "kepler",
            "pascal",
            "volta",
            "ampere",
            "hopper",
            "blackwell",
            "gb10",
            "all-major",
        ),
        description="GPU architecture for +cuda. 'auto' needs a GPU on the build node",
    )

    maintainers("i-kanamori")

    def compute_applications_section(self):
        gpu = self.spec.satisfies("+cuda")

        # Scaling starts from the smallest dimension of the process grid, the first
        # one listed if several are equal, and goes on in this order. t comes first
        # and x last, because x has the strictest limit on its local size.
        if self.spec.satisfies("exec_mode=test"):
            # Same problem as sample_1gpu and sample_x86: H(diff) = 0.00083995
            lattice = {"lt": 8, "lz": 8, "ly": 8, "lx": 8}
            n_threads = 1
            if gpu or self.spec.satisfies("+strong"):
                # 4 processes would leave no room for further division
                grid = {"pt": 1, "pz": 1, "py": 1, "px": 1}
            else:
                grid = {"pt": 2, "pz": 2, "py": 1, "px": 1}
        # Must be exec_mode=perf. The sizes are those of the application developer.
        elif gpu:
            # 32x16x16x16 per GPU on 16 GPUs
            lattice = {"lt": 32, "lz": 32, "ly": 32, "lx": 64}
            grid = {"pt": 2, "pz": 2, "py": 2, "px": 2}
        else:
            # 32x16x8x12 per process on 48 processes, for Fugaku with one process
            # of 12 threads per CMG
            lattice = {"lt": 36, "lz": 32, "ly": 32, "lx": 64}
            grid = {"pt": 3, "pz": 4, "py": 2, "px": 2}
            n_threads = 12

        # Number of processes in each dimension
        self.add_experiment_variable("n_resources_dict", grid, True)
        # Global lattice size in each dimension
        self.add_experiment_variable("total_problem_size_dict", lattice, True)
        # H(diff) grows with the volume. Half of the default length keeps the time
        # evolution stable on the large lattice (from the application developer).
        if self.spec.satisfies("exec_mode=perf"):
            self.add_experiment_variable("trajectory_length", 0.05)

        self.set_required_variables(
            n_resources="{px}*{py}*{pz}*{pt}",
            process_problem_size="({lx}*{ly}*{lz}*{lt})/({px}*{py}*{pz}*{pt})",
            total_problem_size="{lx}*{ly}*{lz}*{lt}",
        )

        def scaled(var, itr, dim, scaling_factor):
            return var.val(dim) * scaling_factor

        def fixed(var, itr, dim, scaling_factor):
            return var.val(dim)

        self.register_scaling_config(
            {
                ScalingMode.Strong: {
                    "n_resources_dict": scaled,
                    "total_problem_size_dict": fixed,
                },
                ScalingMode.Weak: {
                    "n_resources_dict": scaled,
                    "total_problem_size_dict": scaled,
                },
                ScalingMode.Throughput: {
                    "n_resources_dict": fixed,
                    "total_problem_size_dict": scaled,
                },
            }
        )

        if self.spec.satisfies("+openmp"):
            self.add_experiment_variable("n_threads_per_proc", n_threads, True)
        if gpu:
            self.add_experiment_variable("n_gpus", "{n_resources}", True)
        else:
            self.add_experiment_variable("n_ranks", "{n_resources}", True)

    def compute_applications_section_wrapper(self):
        section = super().compute_applications_section_wrapper()
        self.check_local_lattice()
        return section

    def check_local_lattice(self):
        """Stop at init time if a local lattice is one that the code rejects."""
        # The CPU version (alt_qxs) needs whole SIMD blocks in x and y. The GPU
        # version needs only an even x.
        gpu = self.spec.satisfies("+cuda")
        multiple_of = {"x": 2 if gpu else 8, "y": 1 if gpu else 4, "z": 1, "t": 1}
        for d, unit in multiple_of.items():
            for size, procs in zip(self.variables[f"l{d}"], self.variables[f"p{d}"]):
                if not (isinstance(size, int) and isinstance(procs, int)):
                    continue  # a Ramble expression given on the command line
                if size % procs or (size // procs) % unit:
                    raise BenchparkError(
                        f"l{d}={size} on p{d}={procs}: the local lattice size in {d} "
                        f"must be a multiple of {unit}"
                    )

    def compute_package_section(self):
        self.add_package_spec(self.name, [f"lqcddwfhmc{self.determine_version()}+mpi"])

    def compute_package_section_wrapper(self):
        # The GPU version is OpenACC: the package calls the variant "gpu", and has
        # neither "cuda" nor "cuda_arch", which Benchpark adds for +cuda and ~cuda.
        section = super().compute_package_section_wrapper()
        device_arch = self.spec.variants["device_arch"][0]
        package = section["packages"][self.name]
        for key, value in package.items():
            package[key] = value.replace(
                "+cuda cuda_arch={cuda_arch}", f"+gpu device_arch={device_arch}"
            ).replace("~cuda", "~gpu")
        return section
