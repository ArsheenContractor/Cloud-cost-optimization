CloudOptimizer – AI-Driven Cloud Cost Intelligence and Autonomous ROI Optimization Platform

Identify. Analyze. Optimize. Measure.

CloudOptimizer is an AI-driven cloud cost optimization platform that monitors AWS resources, identifies underutilized infrastructure, evaluates optimization opportunities using machine learning, and safely executes approved actions to reduce unnecessary cloud expenditure.

The platform combines cloud telemetry, rule-based detection, machine learning assessment, multi-factor decision-making, policy governance and automated execution into a unified FinOps solution.

---

Overview

Cloud resources can continue generating costs even when they are underutilized or no longer required. Identifying these inefficiencies manually across multiple resources can be difficult and time-consuming.

CloudOptimizer addresses this problem by continuously monitoring cloud resource utilization, identifying optimization candidates and generating explainable recommendations.

Rather than directly executing every recommendation, the platform follows a controlled optimization lifecycle involving technical assessment, decision scoring, policy validation and Just-In-Time execution verification.

Key Features

- AWS Resource Monitoring: Discovers and monitors EC2 instances, S3 buckets and Lambda functions.
- Centralized Dashboard: Provides an overview of monitored resources, cost metrics, optimization opportunities and scheduled actions.
- Rule-Based Detection: Identifies potential inefficiencies using predefined business rules and historical telemetry.
- AI-Powered Assessment: Uses trained XGBoost models to evaluate utilization profiles, optimization potential and performance risk.
- Explainable AI: Integrates SHAP to understand the features influencing model predictions.
- Anomaly Detection: Uses statistical Z-score analysis to identify unusual changes in resource utilization.
- Multi-Factor Decision Engine: Ranks optimization alternatives based on cost savings, performance safety, operational feasibility and decision confidence.
- Policy-Based Governance: Validates recommendations against organizational policies and authorization requirements.
- Automated Execution: Executes approved optimization actions through AWS APIs.
- Just-In-Time Verification: Checks the latest resource state and telemetry before execution to prevent unsafe actions.
- Audit History: Maintains records of executed and aborted optimization actions.
- ROI Analysis: Tracks baseline cost, projected savings and realized savings.
- What-If Simulation: Allows users to explore different optimization scenarios and estimate potential financial impact.
- Model Drift Monitoring: Uses Population Stability Index (PSI) to monitor changes in data distributions.

System Architecture

CloudOptimizer follows a modular, multi-stage architecture. Each component has a clearly defined responsibility.

Component| Responsibility
Cloud Data Collector| Collects AWS resource metadata and utilization telemetry.
Rule Engine| Identifies potential optimization candidates using predefined business rules.
AI Assessment Engine| Evaluates resource behaviour, optimization potential and performance risk using ML models.
Decision Engine| Compares and ranks possible optimization actions using weighted scoring.
Policy Engine| Validates recommendations against governance rules and authorization requirements.
Automation Engine| Performs JIT verification and executes approved actions through AWS APIs.
ROI Engine| Calculates projected and realized savings and supports financial simulations.

Optimization Workflow

AWS Resource Discovery → Telemetry Collection → Data Preprocessing → Rule-Based Detection → AI Assessment → Decision Scoring → Policy Validation → JIT Verification → Automated Execution → ROI Measurement

Technology Stack

Frontend

- React 18
- TypeScript
- Vite

Backend

- Python 3.11
- FastAPI
- Uvicorn

Database

- PostgreSQL 16

Cloud Infrastructure

- Amazon Web Services (AWS)
- Amazon EC2
- Amazon S3
- AWS Lambda
- Amazon CloudWatch
- AWS SDK for Python (Boto3)

AI and Machine Learning

- XGBoost
- SHAP
- Statistical Z-score Anomaly Detection
- Population Stability Index (PSI)

Authentication and Notifications

- Firebase Authentication
- Firebase Admin SDK
- Role-Based Access Control (RBAC)
- SMTP Email Notifications

Machine Learning Approach

CloudOptimizer uses trained XGBoost models to perform technical assessments of cloud resources.

The assessment produces three outputs:

1. Utilization Profile: Classifies resource behaviour into Inactive, Low Utility, Steady, Bursty and Cyclic categories.
2. Optimization Potential: Estimates the potential for resource optimization.
3. Performance Risk: Estimates the risk associated with performing an optimization action.

SHAP is integrated to improve model explainability by identifying the contribution of individual input features to predictions.

The platform also includes CPU forecasting, future cost prediction, statistical anomaly detection and model drift monitoring.

Governance and Safe Automation

CloudOptimizer separates recommendation generation from execution to prevent unsafe optimization actions.

Governance Policies

The Policy Engine evaluates recommendations against six policies:

- Production Protection
- Allowed Regions
- Development Rules
- Cost Threshold
- Change Window
- Tag Compliance

Just-In-Time Verification

Before executing an approved EC2 optimization action, the Automation Engine:

- Checks the current EC2 instance state using AWS APIs.
- Evaluates recent processed telemetry.
- Aborts execution if CPU utilization exceeds the configured 10% threshold or recent network activity exceeds 25 MB.
- Applies a six-hour cooldown after an aborted action.
- Records execution outcomes in the audit history.

Approved actions are scheduled with a safety window, allowing operators to review or cancel them before execution.

Financial Impact and ROI

CloudOptimizer distinguishes between three financial measurements:

- Baseline Cost: Estimated cost of monitored cloud resources.
- Projected Savings: Estimated savings from optimization recommendations.
- Realized Savings: Savings attributed to optimization actions that have actually been executed.

For EC2 instances, realized savings are calculated using the actual stopped duration and the instance's hourly cost.

The What-If Simulation allows users to explore optimization coverage, resizing savings and development instance operating hours to estimate different cost-saving scenarios.

Installation and Setup

Prerequisites

Ensure that the following are installed and configured:

- Node.js and npm
- Python 3.11
- PostgreSQL 16
- AWS account with appropriate IAM permissions
- Firebase project with Authentication configured

1. Clone the Repository

git clone <YOUR_REPOSITORY_URL>
cd CloudOptimizer

2. Backend Setup

cd backend

python -m venv venv

Activate the virtual environment.

Windows:

venv\Scripts\activate

Linux/macOS:

source venv/bin/activate

Install dependencies:

pip install -r requirements.txt

Configure the required environment variables and database connection before starting the backend.

Start the FastAPI server:

uvicorn main:app --reload

3. Frontend Setup

Open another terminal:

cd frontend
npm install
npm run dev

The frontend development server will start using Vite.

4. Database Configuration

Create a PostgreSQL database and configure the database connection string in the backend environment variables.

Run the database initialization or migration procedure used by the project before starting the application.

5. AWS Configuration

Configure AWS credentials and IAM permissions for the required resource discovery, CloudWatch monitoring and approved optimization operations.

Use environment variables or an appropriate AWS credential provider. Never commit AWS access keys or secret credentials to the repository.

6. Firebase Configuration

Configure Firebase Authentication and the required Firebase Admin SDK credentials for authentication and role-based access management.

---

Security Considerations

- AWS access should follow the principle of least privilege.
- Credentials and secret keys must be stored securely.
- Destructive actions must pass governance and authorization checks.
- Just-In-Time verification is performed before execution.
- Optimization actions are recorded in audit history.
- Production resources must be protected against unauthorized destructive actions.

Project Objectives

- To monitor AWS cloud resources and collect utilization telemetry.
- To identify underutilized resources through rule-based analysis.
- To assess optimization opportunities using machine learning models.
- To rank optimization actions through multi-factor decision-making.
- To enforce governance policies before resource modification.
- To automate approved optimizations with execution-time safety checks.
- To measure projected and realized financial savings.

Future Enhancements

- Extend optimization coverage to additional AWS services.
- Improve model performance using additional resource telemetry and feedback.
- Enhance cost forecasting and optimization recommendations.
- Expand cloud provider support.
- Improve automated resource optimization and governance capabilities.

Project Information

Project Name: CloudOptimizer

Project Type: Final Year B.Tech Computer Science and Engineering Project

Domain: Cloud Computing, FinOps, Artificial Intelligence and Machine Learning

Primary Cloud Provider: Amazon Web Services (AWS)

---

CloudOptimizer – Making Cloud Cost Optimization Intelligent, Explainable and Safe to Execute.
