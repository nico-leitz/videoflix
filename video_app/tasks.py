import os
import shutil
import subprocess
from django.conf import settings
from django.core.cache import cache
from .models import Video

VIDEO_LIST_CACHE_KEY = 'video_list'
HLS_RESOLUTIONS = {
    '480p': 'scale=-2:480',
    '720p': 'scale=-2:720',
    '1080p': 'scale=-2:1080',
}


def build_hls_command(source_path, output_dir, scale_filter):
    """Builds the FFmpeg command for HLS segmentation."""
    segment_pattern = os.path.join(output_dir, '%03d.ts')
    playlist_path = os.path.join(output_dir, 'index.m3u8')
    return [
        'ffmpeg', '-y', '-i', source_path, '-vf', scale_filter,
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
        '-c:a', 'aac', '-b:a', '128k', '-hls_time', '10',
        '-hls_playlist_type', 'vod',
        '-hls_segment_filename', segment_pattern, playlist_path,
    ]


def convert_resolution(video_id, source_path, resolution, scale_filter):
    """Converts a source video into one HLS resolution folder."""
    output_dir = os.path.join(
        settings.MEDIA_ROOT, 'hls', str(video_id), resolution
    )
    os.makedirs(output_dir, exist_ok=True)
    command = build_hls_command(source_path, output_dir, scale_filter)
    subprocess.run(command, check=True)


def create_thumbnail_file(source_path, full_path):
    """Runs FFmpeg to capture a single preview frame."""
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    command = [
        'ffmpeg', '-y', '-ss', '00:00:01', '-i', source_path,
        '-vframes', '1', full_path,
    ]
    subprocess.run(command, check=True)


def generate_thumbnail(video_id, source_path):
    """Creates and saves a thumbnail if the video has none yet."""
    video = Video.objects.filter(pk=video_id).first()
    if not video or video.thumbnail:
        return
    rel_path = f'thumbnails/video_{video_id}.jpg'
    full_path = os.path.join(settings.MEDIA_ROOT, rel_path)
    create_thumbnail_file(source_path, full_path)
    Video.objects.filter(pk=video_id).update(thumbnail=rel_path)
    cache.delete(VIDEO_LIST_CACHE_KEY)


def process_video_hls(video_id, source_path):
    """Background RQ task that creates HLS streams and a thumbnail."""
    for resolution, scale_filter in HLS_RESOLUTIONS.items():
        convert_resolution(video_id, source_path, resolution, scale_filter)
    generate_thumbnail(video_id, source_path)


def delete_video_files(video_id, source_path, thumbnail_path):
    """Removes original video, thumbnail, and generated HLS folder."""
    for file_path in (source_path, thumbnail_path):
        if file_path and os.path.isfile(file_path):
            os.remove(file_path)
    hls_dir = os.path.join(settings.MEDIA_ROOT, 'hls', str(video_id))
    if os.path.isdir(hls_dir):
        shutil.rmtree(hls_dir)