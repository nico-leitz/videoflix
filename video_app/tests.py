import os
import tempfile
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from video_app.models import Video
from video_app.tasks import VIDEO_LIST_CACHE_KEY, delete_video_files

User = get_user_model()
TEST_CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}
}


@override_settings(CACHES=TEST_CACHES)
class VideoAPITests(APITestCase):
    """Tests for video listing, caching, HLS streaming, and cleanup."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.media_override = override_settings(MEDIA_ROOT=self.temp_dir.name)
        self.media_override.enable()
        cache.clear()
        self.user = User.objects.create_user(
            email='viewer@example.com',
            password='Password123!',
            is_active=True,
        )

    def tearDown(self):
        cache.clear()
        self.media_override.disable()
        self.temp_dir.cleanup()

    def _authenticate(self):
        self.client.post(
            reverse('login'),
            {'email': self.user.email, 'password': 'Password123!'},
            format='json',
        )

    def _create_video(self, title='Test Movie'):
        video_file = SimpleUploadedFile(
            'sample.mp4', b'fake-mp4', content_type='video/mp4'
        )
        return Video.objects.create(
            title=title,
            description='Short description',
            category='drama',
            video_file=video_file,
        )

    def _create_hls_file(self, movie_id, resolution, filename, content):
        hls_dir = os.path.join(
            self.temp_dir.name, 'hls', str(movie_id), resolution
        )
        os.makedirs(hls_dir, exist_ok=True)
        file_path = os.path.join(hls_dir, filename)
        with open(file_path, 'wb') as hls_file:
            hls_file.write(content)
        return file_path

    def test_video_list_requires_authentication(self):
        res = self.client.get(reverse('video-list'))
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    @patch('video_app.signals.enqueue_hls_conversion')
    def test_video_list_returns_videos_and_caches_result(self, _mock_rq):
        self._create_video('Demo Video')
        self._authenticate()
        res = self.client.get(reverse('video-list'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]['title'], 'Demo Video')
        self.assertIsNotNone(cache.get(VIDEO_LIST_CACHE_KEY))

    @patch('video_app.signals.enqueue_hls_conversion')
    def test_cache_invalidated_on_video_save_and_delete(self, _mock_rq):
        video = self._create_video('Cached Movie')
        cache.set(VIDEO_LIST_CACHE_KEY, [{'title': 'Stale'}])
        video.title = 'Updated Movie'
        video.save()
        self.assertIsNone(cache.get(VIDEO_LIST_CACHE_KEY))
        cache.set(VIDEO_LIST_CACHE_KEY, [{'title': 'Stale'}])
        video.delete()
        self.assertIsNone(cache.get(VIDEO_LIST_CACHE_KEY))

    def test_hls_playlist_requires_auth_and_serves_m3u8(self):
        self._create_hls_file(1, '480p', 'index.m3u8', b'#EXTM3U\n')
        url = reverse('video-playlist', args=[1, '480p'])
        unauth = self.client.get(url)
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)
        self._authenticate()
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn('application/vnd.apple.mpegurl', res['Content-Type'])

    def test_hls_playlist_rejects_invalid_resolution(self):
        self._authenticate()
        url = reverse('video-playlist', args=[1, '999p'])
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    def test_hls_segment_serves_ts_file_and_blocks_non_ts(self):
        self._create_hls_file(1, '720p', '000.ts', b'ts-bytes')
        self._authenticate()
        ok_url = reverse('video-segment', args=[1, '720p', '000.ts'])
        ok_res = self.client.get(ok_url)
        self.assertEqual(ok_res.status_code, status.HTTP_200_OK)
        self.assertIn('video/MP2T', ok_res['Content-Type'])
        ok_res.close()
        bad_url = reverse('video-segment', args=[1, '720p', 'index.m3u8'])
        bad_res = self.client.get(bad_url)
        self.assertEqual(bad_res.status_code, status.HTTP_404_NOT_FOUND)

    @patch('video_app.signals.enqueue_hls_conversion')
    def test_delete_video_files_removes_source_and_hls_folder(self, _mock):
        video = self._create_video('Cleanup Movie')
        source_path = video.video_file.path
        hls_file = self._create_hls_file(
            video.id, '480p', 'index.m3u8', b'#EXTM3U\n'
        )
        delete_video_files(video.id, source_path, None)
        self.assertFalse(os.path.exists(source_path))
        self.assertFalse(os.path.exists(hls_file))