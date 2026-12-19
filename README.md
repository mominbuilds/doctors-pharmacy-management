# Doctors Pharmacy Management System

A Django-based pharmacy management application designed to manage medicines, inventory, suppliers, purchases, billing, and financial reporting through a centralized web interface.

## Features

### Dashboard and User Management
- Admin and staff accounts
- Role-based access and permissions
- Separate admin and staff dashboards

### Medicine Management
- Medicine records and categories
- Medicine batch management
- Minimum stock level configuration
- Inventory overview

### Inventory Management
- Stock movement tracking
- Purchase-related stock updates
- Batch-level inventory records

### Purchase Management
- Supplier management
- Purchase creation and management
- Purchase records and details

### Billing
- Billing and checkout
- Invoice generation and viewing

### Financial Reports
- Financial reporting dashboard
- Business reporting and records

## Screenshots

### 1. Admin Dashboard
![Admin Dashboard](screenshots/admin-dashboard.png)

### 2. Billing & Checkout
![Billing and Checkout](screenshots/billing-checkout.png)

### 3. Inventory Overview
![Inventory Overview](screenshots/inventory-overview.png)

### 4. Medicines
![Medicines](screenshots/medicines.png)

### 5. Categories
![Categories](screenshots/categories.png)

### 6. Purchases
![Purchases](screenshots/purchases.png)

### 7. Stock Ledger
![Stock Ledger](screenshots/stock-ledger.png)

### 8. Suppliers
![Suppliers](screenshots/suppliers.png)

### 9. Financial Reports
![Financial Reports](screenshots/financial-reports.png)

### 10. Staff Management
![Staff Management](screenshots/staff-management.png)

### 11. Staff Dashboard
![Staff Dashboard](screenshots/staff-dashboard.png)

## Technology Stack

- Python
- Django 6.1.3
- SQLite
- HTML
- CSS
- JavaScript

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/mominbuilds/doctors-pharmacy-management.git
cd doctors-pharmacy-management
```

### 2. Create and activate a virtual environment

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Apply database migrations

```bash
py manage.py migrate
```

### 5. Create an administrator account (for a new installation)

```bash
py manage.py createsuperuser
```

### 6. Run the development server

```bash
py manage.py runserver
```

Open your browser:

http://127.0.0.1:8000/

## GitHub Repository

https://github.com/mominbuilds/doctors-pharmacy-management