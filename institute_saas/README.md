# EduPulse SaaS — Monthly Subscription Institute Software

A brand-new, multi-tenant **Django + Tailwind CSS** monthly subscription platform where any institute can register, choose its required modules, add custom operational needs, and run an isolated workspace.

## End-to-End Flow

1. **Public Landing & Monthly Plans (`/`)** — Institutes compare **Starter**, **Growth**, and **Enterprise** monthly plans and modular add-ons.
2. **Step 1 — Institute Registration (`/register/`)** — Creates the institute tenant (`INSxxx`), owner account, and starts a **14-day free trial**.
3. **Step 2 — Choose Needs & Custom Trackers (`/onboarding/needs/`)** — Each institute turns ON/OFF built-in modules (`Courses`, `Students`, `Monthly Fees`, `Attendance`, `Staff & Payroll`, `Expenses`, `Reports`, `Custom Needs`) and picks or creates custom needs (`Library`, `Transport`, `Hostel`, `Mock Tests`, or custom fields).
4. **Step 3 — Activate Trial or Pay Monthly (`/onboarding/activate/` & `/billing/checkout/`)** — Start the 14-day free trial or pay immediately (UPI/Card/NetBanking instant activation or Bank Transfer pending operator approval) with printable GST invoices (`INV-YYYYMM-XXXX`).
5. **Tenant-Isolated Workspace (`/app/`)** — Sidebar dynamically shows only that institute's enabled modules and custom needs; team members (`Admin`, `Accountant`, `Teacher`, `Staff`) have role-based permissions.
6. **SaaS Platform Operator Console (`/platform/`)** — Platform admin monitors all registered institutes, MRR, trial extensions, and manual invoice approvals.

## Quick Start

```powershell
cd d:\suresh\netaji_backend\institute_saas
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_saas
..\.venv\Scripts\python.exe manage.py runserver
```

### Demo Accounts (created by `seed_saas`)
- **Alpha Career Academy (Active Growth Plan)**: `alpha@edupulse.in` / `demo1234`
- **Bright Future Tuition (14-Day Trial Starter Plan)**: `bright@edupulse.in` / `demo1234`
- **SaaS Platform Super-Admin**: `superadmin@edupulse.in` / `admin1234`

## Run Tests

```powershell
cd d:\suresh\netaji_backend\institute_saas
..\.venv\Scripts\python.exe manage.py test -v 2
```
