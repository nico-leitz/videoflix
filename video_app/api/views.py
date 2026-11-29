import os
from django.conf import settings
from django.core.cache import cache
from django.http import FileResponse, HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from video_app.models import Video
from .serializers import VideoSerializer

ALLOWED_RESOLUTIONS = {'480p', '720p', '1080p'}
CACHE_TTL = getattr(settings, 'CACHE_TTL', 60 * 15)
VIDEO_LIST_CACHE_KEY = 'video_list'


def get_hls_file_path(movie_id, resolution, filename):
    """Returns a validated HLS file path or None if invalid or missing."""
    if resolution not in ALLOWED_RESOLUTIONS:
        return None
    if os.path.basename(filename) != filename:
        return None
    file_path = os.path.join(
        settings.MEDIA_ROOT, 'hls', str(movie_id), resolution, filename
    )
    return file_path if os.path.isfile(file_path) else None


class VideoListView(APIView):
    """Returns all videos for authenticated users with Redis caching."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        cached_data = cache.get(VIDEO_LIST_CACHE_KEY)
        if cached_data is not None:
            return Response(cached_data, status=status.HTTP_200_OK)
        videos = Video.objects.all().order_by('-created_at')
        serializer = VideoSerializer(
            videos, many=True, context={'request': request}
        )
        cache.set(VIDEO_LIST_CACHE_KEY, serializer.data, timeout=CACHE_TTL)
        return Response(serializer.data, status=status.HTTP_200_OK)


class VideoPlaylistView(APIView):
    """Serves the HLS index.m3u8 playlist for a video resolution."""

    permission_classes = [IsAuthenticated]

    def get(self, request, movie_id, resolution):
        file_path = get_hls_file_path(movie_id, resolution, 'index.m3u8')
        if not file_path:
            return Response(
                {'detail': 'Playlist not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        with open(file_path, 'r', encoding='utf-8') as playlist:
            return HttpResponse(
                playlist.read(),
                content_type='application/vnd.apple.mpegurl',
            )


class VideoSegmentView(APIView):
    """Serves an individual HLS .ts video segment."""

    permission_classes = [IsAuthenticated]

    def get(self, request, movie_id, resolution, segment):
        file_path = get_hls_file_path(movie_id, resolution, segment)
        if not segment.endswith('.ts') or not file_path:
            return Response(
                {'detail': 'Segment not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return FileResponse(
            open(file_path, 'rb'), content_type='video/MP2T'
        )