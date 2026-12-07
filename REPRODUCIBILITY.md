# Reproducibility Guide

This guide describes how to prepare and run the computational experiments for
**Revenue-Based Fixed-Charge Transportation Problem (FCTP-R) with Flow Cover
Inequalities**.

## 1. Repository contents

```text
FCTP-R-Flow-Cover-Inequalities/
├── README.md
├── requirements.txt
├── Code/
│   ├── fctpr_input_data.py
│   ├── fctpr_without_seperation_cut.py
│   └── fctpr_with_seperation_cut.py
├── Instances/
└── Results/
```

- `Code/`: instance generation, baseline FCTP-R model, and FCI separation code.
- `Instances/`: benchmark input instances.
- `Results/`: output workbooks and computational results.

## 2. Software requirements

- Python.
- Pyomo.
- IBM ILOG CPLEX Optimization Studio and its Python interface.
- NumPy, Pandas, and OpenPyXL.

Install the listed Python packages from the repository root:

```bash
python -m pip install -r requirements.txt
```

The CPLEX Python interface is intentionally not included in `requirements.txt`.
Install and configure it according to your IBM CPLEX installation. A valid
CPLEX license is required. Confirm that Pyomo can locate the CPLEX executable.

## 3. Input files and execution order

Run commands from the repository root unless the scripts specify another
working directory.

### Step 1: Generate instances (if required)

```bash
python Code/fctpr_input_data.py
```

The described data-generation script creates `Input_data.xlsx`. Check the
script for the exact output directory, sheet names, and random-seed settings.
If you use the benchmark instances already archived in `Instances/`, use those
files instead of regenerating them.

### Step 2: Prepare the model input workbook

The model scripts are described as expecting a workbook named
`fctp_Input_data.xlsx`. Ensure that the selected instance is placed in the
format and sheet structure expected by the scripts and saved in the path they
read. Verify the workbook name, sheet name, and path in the source code.

### Step 3: Run the baseline model

```bash
python Code/fctpr_without_seperation_cut.py
```

This runs the FCTP-R model without the proposed iterative FCI separation
procedure. The separation script uses the baseline output workbook for the
baseline integer-programming solution, as implemented in the code.

### Step 4: Run the model with FCI separation

```bash
python Code/fctpr_with_seperation_cut.py
```

This runs the implemented supply-node and demand-node FCI separation
procedure and records the computational output.

**Important:** Confirm that the input/output filenames and paths in these
commands match the final Python scripts. Update the instructions if the code
uses different paths or filenames.

## 4. Solver and computational settings

For a reproducible report, document:

- Python and Pyomo versions.
- IBM ILOG CPLEX Optimization Studio / CPLEX version.
- Operating system and hardware/CPU information.
- CPLEX internal-cut setting (`on` or `off`, where applicable).
- Solver time limit and other relevant parameters.
- Number of threads.

The experiments use CPLEX through Pyomo. Runtime and solver-generated cuts
may vary across machines, solver versions, thread settings, and parameters.

## 5. Random instance generation

For exact reproduction of generated instances, document the random seed used
by the generator. If no fixed seed is set, generated data may differ between
runs. In that case, use the exact Excel instances archived in `Instances/`.

Also record each instance's dimensions and parameter settings.

## 6. Comparing results

Compare reproduced outputs with the workbooks in `Results/`. Relevant measures
include:

- LP relaxation objective and integrality gap before and after FCI separation.
- Number of supply-node and demand-node FCIs generated.
- Separation time and total computational time.
- CPLEX internal-cut setting.

Small runtime or solver-cut differences can occur across computational
environments. Compare objective values, gaps, and algorithmic outcomes as
well as runtime.

## 7. Reproducibility checklist

- [ ] All three Python scripts are in `Code/`.
- [ ] The benchmark input workbooks are in `Instances/`.
- [ ] Output workbooks supporting the reported tables are in `Results/`.
- [ ] Python dependencies and CPLEX installation requirements are documented.
- [ ] Input filenames, sheet names, and paths match the code.
- [ ] Python, Pyomo, CPLEX, hardware, thread, and time-limit settings are stated.
- [ ] Random seeds are fixed and documented, or exact generated instances are
      archived.
- [ ] The scripts run in the documented order from a clean environment.

---

**Verification note:** This guide is a starting template based on the project
structure and workflow described so far. Before publishing, verify every
filename, path, workbook sheet, solver setting, and command against the final
source files. Do not state software versions or random seeds until they have
been checked in the actual environment and code.
