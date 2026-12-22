# Native intake v1.9.6: Narval large-RNA sort storage

The observed KQ0003 STAR BAM requires about961GiB of spill headroom under the
existing0.30*input+16GiB guard; its allocated node failed that guard before
sorting. Narval now selects the shared task work directory for STAR BAMs at
least2TiB. Smaller inputs retain node-local execution. This is a conservative
site cutoff, not a hardware-capacity claim. Both routes check the same required
free space and preserve symlinked input, native sort options and all records.
No reference, caller, CPU, memory or time setting changes. Shared spill trades
local-disk performance for a capacity-valid execution; no payload cleanup or
input copy is added. The task logs selected storage and measured available space.

Cluster-specific policy is in conf/narval_rna_sort_storage.config, applied last
through narval_final.config for new native Narval packages. Frozen recovery uses
conf/narval_runtime_recovery.config, combining storage policy with the v1.9.5
LINX plotting guard. Fir and Frontenac keep their existing storage policy.

The published synthetic native-module canary exercises node-local and shared
routes, forces a small spill, compares100000records and coordinate headers,
and checks unrelated DNA/fixture tasks remain cached and inputs remain symlinks.
Its documented test-only environment cutoff forces the shared route with tiny
synthetic data; production defaults remain in the Narval config.
