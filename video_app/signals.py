import django_rq
from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from .models import Video
from .tasks import (
    VIDEO_LIST_CACHE_KEY,
    delete_video_files,
    process_video_hls,
)


def enqueue_hls_conversion(video_id, video_path):
    """Pushes the HLS conversion job onto the default RQ queue."""
    queue = django_rq.get_queue('default')
    queue.enqueue(process_video_hls, video_id, video_path)


@receiver(post_save, sender=Video)
def video_post_save(sender, instance, created, **kwargs):
    """Invalidates cache and queues HLS conversion for new videos."""
    cache.delete(VIDEO_LIST_CACHE_KEY)
    if created and instance.video_file:
        transaction.on_commit(
            lambda: enqueue_hls_conversion(
                instance.id,
                instance.video_file.path,
            )
        )


@receiver(post_delete, sender=Video)
def video_post_delete(sender, instance, **kwargs):
    """Invalidates cache and deletes stored files on video removal."""
    cache.delete(VIDEO_LIST_CACHE_KEY)
    video_path = instance.video_file.path if instance.video_file else None
    thumb_path = instance.thumbnail.path if instance.thumbnail else None
    delete_video_files(instance.id, video_path, thumb_path)