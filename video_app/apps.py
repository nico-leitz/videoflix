from django.apps import AppConfig


class VideoAppConfig(AppConfig):
    """App configuration that registers video signals on startup."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'video_app'

    def ready(self):
        from . import signals