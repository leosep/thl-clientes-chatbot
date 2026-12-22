# The Highlight - WhatsApp Chatbot

> ⚠️ **Work in Progress** - This project is currently under development.

WhatsApp Chatbot for The Highlight, a leading professional photography and social media content company in the Dominican Republic.

## Quick Start

```bash
# Clone and setup
git clone https://github.com/leosep/thl-clientes-chatbot.git
cd the-highlight-chatbot

# Create virtual environment
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
nano .env  # Edit with your credentials

# Run services
python chatbot.py       # Backend API (port 5001)
python admin.py         # Admin Panel (port 8001)
python whatsapp_bot.py   # WhatsApp Webhook (port 3001)
```

## Architecture

```
Internet → Nginx (443) → Flask Apps
                      ├── WhatsApp Bot (3001)
                      ├── Admin Panel (8001)
                      └── Chatbot Backend (5001)
                              ↓
                          MariaDB
```

## Project Structure

```
the-highlight-chatbot/
├── admin.py                 # Admin panel Flask app
├── chatbot.py              # Chatbot backend Flask app
├── whatsapp_bot.py         # WhatsApp webhook handler
├── requirements.txt        # Python dependencies
├── .env.example           # Environment template
├── README.md              # This file
├── config/                # Configuration
│   ├── settings.py        # Environment variables
│   └── security.py        # Security utilities
├── database/              # Database
│   ├── __init__.py        # SQLAlchemy init
│   └── models.py          # User, Call, Session models
├── services/              # Business logic
│   ├── __init__.py
│   ├── openai_service.py  # OpenAI API integration
│   ├── session_service.py # User sessions
│   └── call_service.py    # Call management
├── routes/                # Flask blueprints
│   ├── __init__.py
│   ├── auth.py           # Login/logout routes
│   ├── calls.py          # Call management routes
│   ├── users.py          # User management routes
│   └── api.py            # REST API endpoints
├── web/                  # Admin templates
│   ├── templates/        # HTML templates
│   └── static/           # CSS, JS assets
├── static/               # Web chat interface
│   ├── chat.html
│   ├── chat.js
│   └── chat.css
└── backend/
    └── docs_clientes/    # Chatbot knowledge base (PDFs)
```

## Features

- **WhatsApp Integration**: Receive and respond to messages via WhatsApp Cloud API
- **Admin Panel**: Manage users, calls, and view statistics
- **OpenAI Integration**: AI-powered responses using GPT-4o-mini
- **Document Q&A**: Chatbot reads PDF documents to answer questions
- **Call Scheduling**: Schedule callbacks for customers
- **Secure Authentication**: Password hashing, session management

## Configuration

### Environment Variables

Copy `.env.example` to `.env` and configure:

```bash
# Security
SECRET_KEY=your-secret-key-here
BACKEND_SECRET_KEY=your-backend-secret-key
ADMIN_PASSWORD=initial-admin1-password
AGENT_PASSWORD=initial-agent1-password

# WhatsApp
WHATSAPP_ACCESS_TOKEN=your-token
WHATSAPP_VERIFY_TOKEN=your-verify-token
WHATSAPP_PHONE_NUMBER_ID=your-phone-id
WHATSAPP_APP_SECRET=your-app-secret   # verifies that webhooks come from Meta

# OpenAI
OPENAI_API_KEY=sk-your-openai-key

# Database
DB_HOST=localhost
DB_USER=chatbot
DB_PASSWORD=your-password
DB_NAME=the_highlight_chatbot

# Ports
BOT_PORT=3001
ADMIN_PORT=8001
BACKEND_PORT=5001
```

## Database Migrations

This project uses Flask-Migrate for database migrations.

### Initial Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Initialize migrations (first time only)
flask db init

# Create initial migration
flask db migrate -m "Initial migration"

# Apply migration
flask db upgrade
```

### After Model Changes

When you modify models in `database/models.py`:

```bash
# Generate new migration
flask db migrate -m "Description of changes"

# Apply migration
flask db upgrade
```

### Migration Commands

```bash
# Show current migration status
flask db current

# Show migration history
flask db history

# Rollback one migration
flask db downgrade

# Rollback to specific migration
flask db downgrade <revision>
```

### Note

Make sure your `.env` file is loaded before running Flask-Migrate commands:

```bash
source .env
flask db migrate -m "your message"
```

## Running with Nginx

### 1. Install Nginx

```bash
sudo apt install nginx
```

### 2. Configure Virtual Host

```nginx
server {
    listen 443 ssl http2;
    server_name chatbot.yourdomain.com;
    
    ssl_certificate /etc/letsencrypt/live/chatbot.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/chatbot.yourdomain.com/privkey.pem;
    
    location /webhook {
        proxy_pass http://127.0.0.1:3001;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }
    
    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }
}
```

Set `TRUSTED_PROXIES=1` in `.env` so the apps see the real client IP.

### 3. SSL with Let's Encrypt

```bash
sudo certbot --nginx -d chatbot.yourdomain.com
```

## Systemd Services

Create `/etc/systemd/system/chatbot.service`:

```ini
[Unit]
Description=The Highlight Chatbot Backend
After=network.target mariadb.service

[Service]
Type=simple
User=administrator
WorkingDirectory=/path/to/the-highlight-chatbot
Environment=PATH=/path/to/venv/bin
ExecStart=/path/to/venv/bin/python chatbot.py
Restart=always

StandardOutput=append:/var/log/chatbot.log
StandardError=append:/var/log/chatbot_error.log

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable chatbot
sudo systemctl start chatbot
```

## Security Features

- All credentials via environment variables
- Password hashing with Werkzeug
- SQL injection prevention via SQLAlchemy
- XSS prevention via input sanitization
- Rate limiting on WhatsApp webhook
- Secure session cookies (HttpOnly, SameSite)
- SSL/TLS termination via Nginx

## Tests

```bash
python -m pytest
```

They use a temporary SQLite database and never call WhatsApp or OpenAI.

## Troubleshooting

```bash
# Check service status
sudo systemctl status chatbot

# View logs
sudo journalctl -u chatbot -f

# Check database connection
mysql -u chatbot -p the_highlight_chatbot

# Test webhook endpoint
curl https://your-domain/webhook
```

## License

© 2024 The Highlight. All rights reserved.
