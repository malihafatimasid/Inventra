# Inventra Final — Smart Inventory Management System

Full-stack project using **React + Tailwind CSS**, **Python Flask REST API**, and **SQLite**.

## Features
- Dashboard statistics
- Add, edit and delete products
- Category overview
- Stock increase/decrease and movement history
- Product search and category filtering
- Low-stock alerts
- Inventory report with CSV export
- Sidebar navigation and responsive layout

## Requirements
- Python 3.10+
- Node.js 18+

## Run the backend (Terminal 1)
Open a terminal in the `backend` folder and run:

Windows PowerShell:
```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```
If script activation is blocked, use `venv\Scripts\python.exe -m pip install -r requirements.txt` and `venv\Scripts\python.exe app.py`.

The SQLite database file `backend/inventra.db` is created automatically the first time the backend starts. No MySQL installation or database setup is needed.

## Run the frontend (Terminal 2)
Open a second terminal in the `frontend` folder:
```powershell
npm install
npm run dev
```
Open the local URL shown by Vite (usually http://localhost:5173).

The frontend calls the Flask API at http://127.0.0.1:5000/api.
