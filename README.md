# 🛡️ RiskLens

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Open%20RiskLens-6366F1?style=for-the-badge&logo=vercel&logoColor=white)](https://risklens-pied.vercel.app/)
[![CI](https://github.com/shobhitrao/RiskLens/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/shobhitrao/RiskLens/actions/workflows/ci.yml)
### AI-Powered Transaction Fraud Detection & Risk Intelligence Platform

<p align="center">
  An intelligent, explainable, and real-time fraud monitoring platform powered by Machine Learning, SHAP, and configurable risk rules.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" />
  <img src="https://img.shields.io/badge/React-TypeScript-61DAFB?style=for-the-badge&logo=react&logoColor=black" />
  <img src="https://img.shields.io/badge/PostgreSQL-Database-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" />
  <img src="https://img.shields.io/badge/Machine_Learning-XGBoost-orange?style=for-the-badge" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/SHAP-Explainable_AI-purple?style=flat-square" />
  <img src="https://img.shields.io/badge/WebSocket-Real--Time-black?style=flat-square" />
  <img src="https://img.shields.io/badge/JWT-Authentication-blue?style=flat-square" />
  <img src="https://img.shields.io/badge/Deployment-Render%20%7C%20Vercel-46E3B7?style=flat-square" />
</p>

---

## 📌 Overview

**RiskLens** is an end-to-end FinTech fraud detection and transaction risk intelligence platform designed to identify suspicious financial transactions using a hybrid approach combining Machine Learning and configurable rule-based detection.

The platform integrates three trained ML algorithms:

- Logistic Regression
- Random Forest
- XGBoost

It combines their predictions with a database-configurable risk engine to generate a unified transaction risk score.

Using **SHAP explainability**, RiskLens provides insights into why a transaction was flagged, helping fraud analysts make informed investigation decisions.

### Key Highlights

- 🤖 Hybrid ML + Rule-Based Fraud Detection
- 🧠 Explainable AI with SHAP
- ⚡ Real-Time Transaction Monitoring via WebSockets
- 🔐 JWT Authentication with Access/Refresh Tokens and RBAC
- 📊 Interactive Fraud Analytics Dashboard
- 🔎 Persistent Fraud Investigation & Case Management
- 📁 CSV Batch Upload and Prediction
- 📈 ML Model Performance Monitoring
- 📝 Immutable Administrative Audit Logs

> **Important — Simulation Notice**
>
> RiskLens is an educational and demonstration platform. It does not connect to live banking infrastructure or process real financial payments. All transactions are simulated or manually supplied and explicitly tagged with `is_simulated: true` and their corresponding source (`simulated`, `manual`, or `batch_csv`).

---

## 🏗️ System Architecture

```mermaid
flowchart TB
    A["Synthetic Simulator"]
    B["Manual Transaction Input"]
    C["Batch CSV Upload"]

    A --> D["FastAPI Backend"]
    B --> D
    C --> D

    D --> E["Shared Feature Engineering"]

    E --> F["Machine Learning Models"]
    E --> G["Configurable Rule Engine"]

    F --> H["Hybrid Risk Combiner"]
    G --> H

    H --> I["Risk Score & Fraud Decision"]

    I --> J["PostgreSQL Database"]
    I --> K["Authenticated WebSocket"]

    J --> L["Transactions, Cases & Audit Logs"]
    K --> M["Real-Time Monitoring"]

    L --> N["React + TypeScript Dashboard"]
    M --> N
```

### Architecture Components

| Component | Technology | Responsibility |
|---|---|---|
| Frontend | React + TypeScript | Analyst workstation |
| Backend | FastAPI | REST APIs and business logic |
| ML Engine | Scikit-learn + XGBoost | Fraud prediction |
| Explainability | SHAP | Feature-level explanations |
| Risk Engine | Python + PostgreSQL | Configurable fraud rules |
| Database | PostgreSQL | Persistent application data |
| Streaming | WebSocket | Real-time transaction updates |
| Authentication | JWT | Access control and RBAC |
| Migrations | Alembic | Database schema management |

---

## 🚀 Core Features

### 1. Intelligent Fraud Detection

RiskLens uses a hybrid fraud detection architecture:

- Logistic Regression
- Random Forest
- XGBoost
- Configurable rule-based engine
- Weighted hybrid risk scoring
- Fraud flag threshold configuration

### 2. Explainable AI — SHAP

Instead of simply returning a fraud prediction, RiskLens explains the factors contributing to the decision.

- Local transaction-level SHAP explanations.
- Global feature importance.
- Mean absolute SHAP importance.
- Rule-hit frequency analysis.

### 3. Real-Time Transaction Monitoring

- Authenticated WebSocket connection.
- Live transaction feed.
- Start, Pause, and Stop controls.
- Automatic reconnection.
- Live fraud alert notifications.
- Configurable simulator parameters.

### 4. Secure Authentication & Authorization

- JWT access and refresh tokens.
- Role-Based Access Control (RBAC).
- Admin and Analyst roles.
- Protected API endpoints.
- User activation and deactivation.
- Administrative audit tracking.

### 5. Fraud Investigation & Case Management

- Persistent investigation cases.
- Case assignment.
- Priority management.
- Investigation status tracking.
- Resolution summaries.
- Timeline notes and activity history.

### 6. Batch Transaction Analysis

- CSV file upload.
- PaySim and enriched CSV support.
- Batch prediction.
- Job history


---

## 🧪 Continuous Integration

The GitHub Actions workflow runs backend linting, reproducible ML model training, PostgreSQL migrations, the Pytest suite, frontend type-checking, and a production build on pushes and pull requests targeting the main branches.

[View workflow runs](https://github.com/shobhitrao/RiskLens/actions/workflows/ci.yml)

## 📄 License

A license has not yet been specified in this repository. Until a license file is added, do not assume that the code is available for reuse, modification, or redistribution.
