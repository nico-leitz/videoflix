from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from video_app.models import Video
from .serializers import VideoSerializer

CACHE_TTL = getattr(settings, 'CACHE_TTL', 60 * 15)
VIDEO_LIST_CACHE_KEY = 'video_list'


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