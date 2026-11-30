# Videoflix Backend

Django REST Framework backend for the **Videoflix** video streaming platform. It provides HttpOnly-cookie-based JWT authentication, automated HLS video transcoding (`480p`, `720p`, `1080p`) via FFmpeg and Django-RQ, automatic thumbnail generation, Redis caching, and a containerized Docker setup.

## Features

- **Authentication:** Email-based registration with HTML activation emails, HttpOnly JWT cookies (`access_token`, `refresh_token`), token refresh, logout with refresh-token blacklisting, and password reset flow.
- **Video Processing:** Automatic background conversion of uploaded videos into HLS playlists (`index.m3u8`) and `.ts` segments (`480p`, `720p`, `1080p`) plus automatic thumbnail capture via FFmpeg and Django-RQ.
- **Performance & Cleanup:** Redis caching for the video list with automatic invalidation on model changes, and automatic removal of original videos, thumbnails, and HLS folders on deletion.
- **Containerized Stack:** Full multi-service setup with Django/Gunicorn, PostgreSQL, Redis, and Django-RQ worker via Docker Compose.

## Tech Stack

- Python 3.12, Django, Django REST Framework, `djangorestframework-simplejwt`
- PostgreSQL 19
- Redis 7 & Django-RQ
- FFmpeg
- Docker & Docker Compose

## Before Using Docker (Setup & Configuration)

1. **Clone the repository**

   ```bash
   git clone https://github.com/nico-leitz/videoflix.git
   cd videoflix
   ```

2. **Create the environment file**

   ```bash
   cp .env.example .env
   ```

3. **Review and set environment variables in `.env`**

   Open `.env` and ensure `SECRET_KEY`, database values (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST=db`, `DB_PORT=5432`), Redis values (`REDIS_HOST=redis`, `REDIS_PORT=6379`, `REDIS_DB=1`), and superuser credentials (`DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_PASSWORD`) are set as needed.

4. **Ensure Docker and Docker Compose are running**

   ```bash
   docker info
   docker compose version
   ```

## Quick Start (Docker)

1. **Build and start all containers**

   ```bash
   docker compose up -d --build
   ```

   The entrypoint script waits for PostgreSQL, runs `collectstatic` and `migrate`, and creates the default superuser automatically.

2. **Verify running containers and logs**

   ```bash
   docker compose ps
   docker compose logs web
   ```

3. **Access the services**

   - API base URL: `http://localhost:8000/api/`
   - Django Admin: `http://localhost:8000/admin/`
   - Django-RQ Dashboard: `http://localhost:8000/django-rq/`

   Default superuser credentials (from `.env.example`):

   - **Email:** `admin@example.com`
   - **Password:** `adminpassword`

## Local Development (without Docker)

Requires local PostgreSQL, Redis, and FFmpeg installations. Set `DB_HOST=localhost` and `REDIS_HOST=localhost` in `.env`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Start the RQ worker in a second terminal:

```bash
source .venv/bin/activate
python manage.py rqworker default
```

## API Endpoints

### Authentication (`user_auth`)

| Method | Endpoint | Auth | Description |
| ----- | ----- | ----- | ----- |
| `POST` | `/api/register/` | Public | Register a new inactive user and send activation email |
| `GET` | `/api/activate/<uidb64>/<token>/` | Public | Activate user account via email link |
| `POST` | `/api/login/` | Public | Authenticate user and set HttpOnly JWT cookies |
| `POST` | `/api/logout/` | Cookie | Blacklist refresh token and clear auth cookies |
| `POST` | `/api/token/refresh/` | Cookie | Renew the HttpOnly `access_token` cookie |
| `POST` | `/api/password_reset/` | Public | Send password reset email |
| `POST` | `/api/password_confirm/<uidb64>/<token>/` | Public | Set a new password using the reset link |

### Videos & HLS Streaming (`video_app`)

| Method | Endpoint | Auth | Description |
| ----- | ----- | ----- | ----- |
| `GET` | `/api/video/` | Cookie | List all videos (cached in Redis) |
| `GET` | `/api/video/<movie_id>/<resolution>/index.m3u8` | Cookie | Serve HLS playlist (`480p`, `720p`, `1080p`) |
| `GET` | `/api/video/<movie_id>/<resolution>/<segment>/` | Cookie | Serve individual `.ts` video segment |

## Running Tests

Inside Docker:

```bash
docker compose exec web python manage.py test
```

Locally:

```bash
python manage.py test
```