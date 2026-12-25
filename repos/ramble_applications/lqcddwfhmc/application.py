# Copyright 2023 Lawrence Livermore National Security, LLC and other
# Benchpark Project Developers. See the top-level COPYRIGHT file for details.
#
# SPDX-License-Identifier: Apache-2.0

from ramble.appkit import *


class Lqcddwfhmc(ExecutableApplication):
    """LQCD-DWF-HMC: 2+1 flavor HMC benchmark for lattice QCD with domain-wall
    fermions, based on Bridge++ (https://bridge.kek.jp/Lattice-code/).
    """

    name = "lqcddwfhmc"

    tags("qcd", "c++", "mpi", "strong-scaling", "weak-scaling")

    # hmc_dwf_eo.elf takes no arguments. It reads main.yaml,
    # HMC_DWF_Nf2p1_eo.yaml and parameter_rational.* from the run directory.
    # The Spack package installs them in share/bridge, and the initial gauge
    # configuration in share.
    executable(
        "copy-input",
        template=[
            "cp {input_dir}/main.yaml {input_dir}/HMC_DWF_Nf2p1_eo.yaml"
            " {input_dir}/parameter_rational.* {experiment_run_dir}/.",
        ],
        use_mpi=False,
    )

    executable(
        "set-parameters",
        template=[
            "sed -i"
            " -e '/^ *lattice_size *:/s|:.*|: [{lx},{ly},{lz},{lt}]|'"
            " -e '/^ *grid_size *:/s|:.*|: [{px},{py},{pz},{pt}]|'"
            " -e '/^ *number_of_thread *:/s|:.*|: {number_of_thread}|'"
            " {experiment_run_dir}/main.yaml",
            "sed -i"
            " -e '/^ *config_filename_input *:/s|:.*|: {gauge_config}|'"
            " -e '/^ *trajectory_length *:/s|:.*|: {trajectory_length}|'"
            " -e '/^ *number_of_steps *:/s|:.*|: [{md_steps},1,3]|'"
            # Only the solvers without restart, which have 1000 here
            " -e '/^ *maximum_number_of_iteration *: *1000 *$/s|:.*|: {max_iteration}|'"
            " {experiment_run_dir}/HMC_DWF_Nf2p1_eo.yaml",
        ],
        use_mpi=False,
    )

    executable("hmc", "hmc_dwf_eo.elf", use_mpi=True)

    workload("hmc", executables=["copy-input", "set-parameters", "hmc"])

    workload_variable(
        "input_dir",
        default="{lqcddwfhmc}/share/bridge",
        description="Directory with the YAML files and rational approximation tables",
        workloads=["hmc"],
    )
    workload_variable(
        "gauge_config",
        default="{lqcddwfhmc}/share/conf_04040408.txt",
        description="Initial 4x4x4x8 gauge configuration, repeated to fill the lattice",
        workloads=["hmc"],
    )

    for _d in "xyzt":
        workload_variable(
            f"l{_d}",
            default="8",
            description=f"Global lattice size in {_d}",
            workloads=["hmc"],
        )
        workload_variable(
            f"p{_d}",
            default="1",
            description=f"Number of MPI processes in {_d}",
            workloads=["hmc"],
        )

    workload_variable(
        "number_of_thread",
        default="{n_threads_per_proc}",
        description="Number of OpenMP threads per process",
        workloads=["hmc"],
    )
    workload_variable(
        "md_steps",
        default="2",
        description="Outermost molecular dynamics steps N. Run time grows as N,"
        " and H(diff) must decrease as 1/N^2",
        workloads=["hmc"],
    )

    workload_variable(
        "trajectory_length",
        default="0.1",
        description="Molecular dynamics time of one trajectory",
        workloads=["hmc"],
    )
    workload_variable(
        "max_iteration",
        default="5000",
        description="Iteration limit of the solvers without restart. The 1000 of"
        " the sample input can be too small for large lattices",
        workloads=["hmc"],
    )

    log = "{experiment_run_dir}/{experiment_name}.out"
    number = r"[-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?"

    # Wall-clock time of one HMC trajectory, without setup and file output
    figure_of_merit(
        "Figure of Merit (FOM)",
        log_file=log,
        fom_regex=r"Elapsed time: each trajectory: total\s+(?P<fom>"
        + number
        + r") sec",
        group_name="fom",
        units="s",
    )
    figure_of_merit(
        "Total time",
        log_file=log,
        fom_regex=r"Elapsed time: Main: total\s+(?P<fom>" + number + r") sec",
        group_name="fom",
        units="s",
    )
    figure_of_merit(
        "H(diff)",
        log_file=log,
        fom_regex=r"\s*H\(diff\)\s+=\s+(?P<fom>" + number + r")",
        group_name="fom",
        units="",
    )
    figure_of_merit(
        "Plaquette",
        log_file=log,
        fom_regex=r"\s*plaq\(final\)\s+=\s+(?P<fom>" + number + r")",
        group_name="fom",
        units="",
    )

    # The run reached the end
    success_criteria(
        "finished", mode="string", match=r"Elapsed time: Main: total", file=log
    )
    # |H(diff)| of 1 or larger means that the result is most likely wrong (README)
    success_criteria(
        "small-H(diff)",
        mode="fom_comparison",
        fom_name="H(diff)",
        formula="{value} > -1.0 and {value} < 1.0",
    )
