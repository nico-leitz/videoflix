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

from video_app.api.views import get_hls_file_path
from video_app.models import Video
from video_app.tasks import (
    HLS_RESOLUTIONS,
    VIDEO_LIST_CACHE_KEY,
    build_hls_command,
    convert_resolution,
    create_thumbnail_file,
    delete_video_files,
    generate_thumbnail,
    process_video_hls,
)

User = get_user_model()
TEST_CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}
}


@override_settings(CACHES=TEST_CACHES)
class VideoAPITests(APITestCase):
    """Tests for video listing, caching, HLS streaming, tasks, and cleanup."""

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
        video = self._create_video('Demo Video')
        self.assertEqual(str(video), 'Demo Video')
        self._authenticate()
        res = self.client.get(reverse('video-list'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]['title'], 'Demo Video')
        self.assertIsNone(res.data[0]['thumbnail_url'])
        self.assertIsNotNone(cache.get(VIDEO_LIST_CACHE_KEY))

        # Zweiter Aufruf liest direkt aus dem Cache
        cached_res = self.client.get(reverse('video-list'))
        self.assertEqual(cached_res.status_code, status.HTTP_200_OK)
        self.assertEqual(cached_res.data[0]['title'], 'Demo Video')

    @patch('video_app.signals.enqueue_hls_conversion')
    def test_video_list_includes_thumbnail_url_when_set(self, _mock_rq):
        video = self._create_video('Thumb Serialized Movie')
        video.thumbnail = SimpleUploadedFile(
            'poster.jpg', b'fake-jpg', content_type='image/jpeg'
        )
        video.save()
        self._authenticate()
        res = self.client.get(reverse('video-list'))
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(res.data[0]['thumbnail_url'])
        self.assertIn('poster.jpg', res.data[0]['thumbnail_url'])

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

    def test_get_hls_file_path_rejects_path_traversal(self):
        self.assertIsNone(get_hls_file_path(1, '480p', '../secret.ts'))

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

    def test_hls_playlist_missing_file_returns_not_found(self):
        self._authenticate()
        url = reverse('video-playlist', args=[99, '480p'])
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

    def test_hls_segment_missing_file_returns_not_found(self):
        self._authenticate()
        url = reverse('video-segment', args=[99, '720p', '000.ts'])
        res = self.client.get(url)
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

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

    def test_build_hls_command_includes_expected_arguments(self):
        cmd = build_hls_command(
            '/tmp/input.mp4', '/tmp/hls/1/720p', 'scale=-2:720'
        )
        self.assertEqual(cmd[0], 'ffmpeg')
        self.assertIn('/tmp/input.mp4', cmd)
        self.assertIn('scale=-2:720', cmd)
        self.assertTrue(cmd[-1].endswith('index.m3u8'))

    @patch('video_app.tasks.subprocess.run')
    def test_convert_resolution_creates_dir_and_runs_ffmpeg(self, mock_run):
        convert_resolution(42, '/tmp/source.mp4', '480p', 'scale=-2:480')
        expected_dir = os.path.join(self.temp_dir.name, 'hls', '42', '480p')
        self.assertTrue(os.path.isdir(expected_dir))
        mock_run.assert_called_once()
        called_cmd = mock_run.call_args[0][0]
        self.assertIn('/tmp/source.mp4', called_cmd)
        self.assertTrue(called_cmd[-1].endswith('index.m3u8'))

    @patch('video_app.tasks.subprocess.run')
    def test_create_thumbnail_file_creates_parent_dir_and_runs_ffmpeg(
        self, mock_run
    ):
        thumb_path = os.path.join(
            self.temp_dir.name, 'thumbnails', 'video_7.jpg'
        )
        create_thumbnail_file('/tmp/source.mp4', thumb_path)
        self.assertTrue(os.path.isdir(os.path.dirname(thumb_path)))
        mock_run.assert_called_once()
        self.assertEqual(mock_run.call_args[0][0][-1], thumb_path)

    @patch('video_app.signals.enqueue_hls_conversion')
    @patch('video_app.tasks.create_thumbnail_file')
    def test_generate_thumbnail_updates_video_and_clears_cache(
        self, mock_thumb, _mock_rq
    ):
        video = self._create_video('Thumb Movie')
        cache.set(VIDEO_LIST_CACHE_KEY, [{'title': 'Cached'}])

        generate_thumbnail(video.id, video.video_file.path)

        video.refresh_from_db()
        self.assertEqual(video.thumbnail, f'thumbnails/video_{video.id}.jpg')
        self.assertIsNone(cache.get(VIDEO_LIST_CACHE_KEY))
        mock_thumb.assert_called_once()

    @patch('video_app.signals.enqueue_hls_conversion')
    @patch('video_app.tasks.create_thumbnail_file')
    def test_generate_thumbnail_skips_when_already_present(
        self, mock_thumb, _mock_rq
    ):
        video = self._create_video('Existing Thumb Movie')
        video.thumbnail = 'thumbnails/existing.jpg'
        video.save()

        generate_thumbnail(video.id, video.video_file.path)

        mock_thumb.assert_not_called()

    @patch('video_app.signals.enqueue_hls_conversion')
    @patch('video_app.tasks.generate_thumbnail')
    @patch('video_app.tasks.convert_resolution')
    def test_process_video_hls_converts_all_resolutions_and_thumbnail(
        self, mock_convert, mock_gen_thumb, _mock_rq
    ):
        video = self._create_video('HLS Pipeline Movie')

        process_video_hls(video.id, video.video_file.path)

        self.assertEqual(mock_convert.call_count, len(HLS_RESOLUTIONS))
        mock_gen_thumb.assert_called_once_with(video.id, video.video_file.path)