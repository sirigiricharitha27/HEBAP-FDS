# HEBAP-FDS: A Hybrid Explainable Behavioral-Aware Privacy-Preserving Fraud Detection System

HEBAP-FDS is a financial fraud detection framework designed to combine behavioral anomaly profiling, privacy-preserving asynchronous federated learning, adversarial defense, adaptive decision-making, and explainable AI. Its goal is to produce interpretable fraud alerts while avoiding the centralization of sensitive customer transaction data.

## Project highlights

- **Behavioral intelligence:** analyzes changes in transaction behavior across temporal, spatial, and transaction-volume features.
- **Asynchronous federated learning:** supports collaborative model training through model/gradient updates rather than centralizing raw customer records.
- **Adversarial defense:** includes mechanisms intended to improve resilience against evasion attempts.
- **Adaptive decision-making:** includes a reinforcement-learning agent for dynamic fraud-detection decisions.
- **Explainable AI:** provides explanation components intended to make flagged transactions easier to interpret.
- **Web application:** Flask backend with a browser-based interface.

## Repository structure

- `app.py` – Flask application entry point
- `pipeline.py` – main HEBAP-FDS pipeline
- `behavioral_layer.py` – behavioral intelligence and anomaly profiling
- `async_federated.py` – asynchronous federated-learning components
- `adversarial_defense.py` – adversarial defense components
- `rl_agent.py` – reinforcement-learning agent
- `xai_module.py` – explainability components
- `secure_aggregator.py` – secure aggregation components
- `gradient_compression.py` – gradient compression utilities
- `caching.py` – caching utilities
- `database.py` – database access and initialization logic
- `static/` – frontend assets
- `test_hebap.py`, `benchmark.py`, `evaluate_pipeline.py` – tests and evaluation scripts
- `HEBAP_FDS_Project_Report.md` – project report
- `HEBAP-FDS_Report_Overleaf.tex`, `HEBAP_FDS_Springer_LNCS.tex` – research-paper source files

## Setup

Use Python 3.10 or later.

```bash
git clone <YOUR_REPOSITORY_URL>
cd HEBAP-FDS
python -m venv .venv
```

Activate the virtual environment:

**Windows PowerShell**
```powershell
.venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install dependencies and start the application:

```bash
pip install -r requirements.txt
python app.py
```

Then open the local address printed by Flask in your browser.

## Authors and affiliation

- Dhivya Mohan
- Sirigiri Charitha
- Dr. G. Sujatha (project/research guidance, as listed in the manuscript)

Department of Networking and Communications, College of Engineering and Technology, SRM Institute of Science and Technology, Kattankulathur, Tamil Nadu, India.

## Research publication

**Paper:** “HEBAP-FDS: A Hybrid Explainable Behavioral-Aware Privacy-Preserving Fraud Detection System”

**Conference record:** IEEE ICNCCom 2026, Conference Record No. 69117.

Add the final IEEE Xplore URL, DOI, and the exact published citation here when available.

## Data and privacy note

The local SQLite database and generated Python cache files are intentionally not included in this public repository. Do not commit real customer data, credentials, API keys, or private institutional information. Use synthetic/demo data when running or demonstrating the application.

## Disclaimer

This repository is an academic/research project. Its experimental results and security properties should be independently validated before any real-world financial deployment.
