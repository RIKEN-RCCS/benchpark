# Copyright 2023 Lawrence Livermore National Security, LLC and other
# Benchpark Project Developers. See the top-level COPYRIGHT file for details.
#
# SPDX-License-Identifier: Apache-2.0

import sys

from ramble.appkit import *


class ScaleLetkf(ExecutableApplication):
    """SCALE-LETKF benchmark execution"""
    name = "scale-letkf"

    # set up
    executable(name='dir_setup',
               template='cp -Lr {scale-letkf}/share/{benchmark_dir}/* . && bash ./prep.sh',
               use_mpi=False,
               index=0)
    executable(name='env_setup',
               template='{tuning_cmds}',
               use_mpi=False,
               index=1)

    # expand files - or, where the site keeps them expanded, link them. The
    # dataset is ~55 GiB that gzip barely shrinks, so unpacking it inside
    # the job is a 55 GiB read plus a 55 GiB write on every run. With an
    # expanded, read-only copy, `cp -rs` builds real directories holding
    # symlinks to its files; the benchmark only reads those and writes its
    # own outputs (const/, anal/, bdy/, the next cycle) beside them. A
    # *_dir that does not exist keeps the tar.
    executable(name='expand1',
               template='if [ -d "{scale_database_dir}" ]; then cp -rs "{scale_database_dir}" .; else tar zxf {scale_database_path}; fi',
               use_mpi=False,
               index=2)
    executable(name='expand2',
               template='if [ -d "{dataset_dir}" ]; then cp -rs "{dataset_dir}" .; else tar zxf {dataset_path}; fi',
               use_mpi=False,
               index=3)

    # execution
    executable(name='pp',
               template='{scale-letkf}/bin/scale-rm_pp_ens {pp_conf}',
               variables={'n_resources': '{pp_ranks}'},
               use_mpi=True,
               index=4)
    executable(name='init',
               template='{scale-letkf}/bin/scale-rm_init_ens {init_conf}',
               variables={'n_resources': '{n_ranks}'},
               use_mpi=True,
               index=5)
    executable(name='run',
               template='{scale-letkf}/bin/scale-rm_ens {run_conf}',
               variables={'n_resources': '{n_ranks}'},
               use_mpi=True,
               index=6)
    executable(name='letkf',
               template='{scale-letkf}/bin/letkf {letkf_conf}',
               variables={'n_resources': '{n_ranks}'},
               use_mpi=True,
               index=7)

    workload('benchmark', ['dir_setup', 'env_setup', 'expand1', 'expand2', 'pp', 'init', 'run', 'letkf'])

    figure_of_merit('Figure of Merit (FOM): SCALE',
                    log_file='{experiment_run_dir}/{experiment_name}.out',
                    fom_regex=r'##### TIMER # SCALE-RM\s+(?P<fom_scale>[0-9.]+)',
                    group_name='fom_scale',
                    units='sec')

    figure_of_merit('Figure of Merit (FOM): LETKF',
                    log_file='{experiment_run_dir}/{experiment_name}.out',
                    fom_regex=r'##### TIMER # LETKF\s+(?P<fom_letkf>[0-9.]+)',
                    group_name='fom_letkf',
                    units='sec')
