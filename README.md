# 🌱 EcoTrack — E-Waste Management System

Full-stack web app with **Flask backend** + **SQLite database** + **file uploads**.

---

## 📁 Project Structure

```
ecotrack/
├── app.py          ← Flask backend (all API routes)
├── index.html      ← Full frontend (open in browser)
├── start.sh        ← One-click startup script
├── ecotrack.db     ← SQLite database (auto-created)
└── uploads/        ← Uploaded photos stored here
```

---

## 🚀 Quick Start

### 1. Requirements
```bash
pip install flask
```

### 2. Start the backend
```bash
cd ecotrack
python3 app.py
# OR
bash start.sh
```

### 3. Open the frontend
Open `index.html` in your browser — OR visit `http://localhost:5000`

### 4. Login
```
Email:    admin@ecotrack.in
Password: password
```

---

## 🔌 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/auth/register` | Register new user |
| POST | `/api/auth/login` | Login, get token |
| GET  | `/api/auth/me` | Get current user |
| POST | `/api/auth/logout` | Logout |
| GET  | `/api/requests` | List requests (with ?status= ?search=) |
| POST | `/api/requests` | Create new request |
| GET  | `/api/requests/:id` | Get single request |
| PUT  | `/api/requests/:id` | Update request |
| DELETE | `/api/requests/:id` | Delete request |
| POST | `/api/upload` | Upload photo (multipart) |
| GET  | `/api/stats` | Get dashboard stats |
| GET  | `/api/activity` | Activity log |
| GET  | `/api/users` | List users (admin only) |
| GET  | `/uploads/:filename` | Serve uploaded file |

All protected routes require: `Authorization: Bearer <token>`

---

## 🗄️ Database Schema

**users** — id, name, email, password (hashed), role, avatar, created_at  
**requests** — id, user_id, device_type, brand_model, quantity, condition, location, notes, status, weight_kg, photo_url, created_at, updated_at  
**sessions** — token, user_id, expires_at  
**activity** — id, user_id, request_id, action, detail, created_at

---

## ✨ Features

- ✅ User registration & login with token auth
- ✅ Password hashing (SHA-256)
- ✅ Session tokens (7-day expiry)
- ✅ CRUD for collection requests
- ✅ Photo upload with safe filenames
- ✅ Live stats from real database
- ✅ Activity logging
- ✅ Search & filter requests
- ✅ CSV export
- ✅ Role-based access (admin/user)
- ✅ CORS enabled for frontend

---

## 🔒 Security Notes

For **production**, upgrade to:
- `bcrypt` for password hashing
- `JWT` (PyJWT) for tokens
- `HTTPS` with a proper server (gunicorn + nginx)
- Environment variables for secrets
