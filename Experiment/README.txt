Operating Systems Experiments

Reusable Linux experiments and measured evidence for file deletion and log rotation.

Essential files in execution order
1. 01a_deleted_file_experiment.py - Measure allocation while deleting and closing a file.
2. 01b_log_rotation_experiment.py - Compare actual logrotate strategies and a controlled interleaving.

Optional files
- Matching _README.md files - Inputs, outputs, parameters, sources and tested runtime versions.
- actual_results/ - Raw deletion measurements and environment records.
- actual_results_README.md - Interpretation of the deletion measurements.
- rotation_results/ - Raw rotation measurements, exact missing IDs, configurations and process diagnosis.
- rotation_results_README.md - Interpretation and limits of the rotation measurements.

Run both scripts in Linux using their documented --output-root parameter.
Use a directory within the Linux filesystem, such as the Ubuntu home directory.
