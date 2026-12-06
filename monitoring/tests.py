from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .cameras import Camera, DEFAULT_CAMERA, selected_camera
from .detection_window import DetectionWindow
from .models import DetectionLog
from .video_manager import open_camera


class DetectionWindowTests(SimpleTestCase):
    def test_each_interval_outputs_the_union_of_observed_classes(self):
        window = DetectionWindow()
        window.configure(5, now=10)
        window.add(["person", "car"])
        window.add(["person", "dog"])
        self.assertEqual(window.due(14.99), [])
        self.assertEqual(window.due(15), ["car", "dog", "person"])
        self.assertEqual(window.due(20), [])
        window.add(["dog"])
        self.assertEqual(window.due(25), ["dog"])

    def test_shorter_interval_keeps_observations_already_collected(self):
        window = DetectionWindow()
        window.configure(5, now=0)
        window.add(["person"])
        window.configure(1, now=2)
        window.add(["car"])
        self.assertEqual(window.due(2.99), [])
        self.assertEqual(window.due(3), ["car", "person"])
        window.configure(None, now=3)
        window.add(["person"])
        self.assertEqual(window.due(4), [])

    def test_a_delayed_output_does_not_shorten_the_next_interval(self):
        window = DetectionWindow()
        window.configure(5, now=0)
        window.add(["person"])
        self.assertEqual(window.due(7), ["person"])
        window.add(["car"])
        self.assertEqual(window.due(10), [])
        self.assertEqual(window.due(12), ["car"])


class CameraCaptureTests(SimpleTestCase):
    @patch("monitoring.video_manager.cv2.VideoCapture")
    def test_fallback_releases_an_interface_that_cannot_read(self, capture):
        first = Mock()
        first.isOpened.return_value = True
        first.read.return_value = (False, None)
        second = Mock()
        second.isOpened.return_value = True
        second.read.return_value = (True, object())
        capture.side_effect = [first, second]
        camera = Camera("camera:alternate", "摄像头", 1, 700, alternates=((0, 1400),))

        self.assertIs(open_camera(camera), second)
        first.release.assert_called_once()
        second.release.assert_not_called()


class MonitoringEndpointsTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="viewer")
        self.client.force_login(user)

    @patch("monitoring.views.cameras.cameras_on_host")
    def test_select_camera_and_keep_unplugged_device_visible(self, enumerate_cameras):
        device = Camera("camera:second", "USB 摄像头", 17, 700)
        enumerate_cameras.return_value = [device]
        url = reverse("camera_settings")
        self.assertEqual(self.client.get(url).json()["selected"], DEFAULT_CAMERA)

        response = self.client.post(
            url, {"camera_id": device.id}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(selected_camera(), device.id)

        enumerate_cameras.return_value = []
        entry = next(
            item
            for item in self.client.get(url).json()["cameras"]
            if item["id"] == device.id
        )
        self.assertFalse(entry["available"])
        response = self.client.post(
            url, {"camera_id": "index:137"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(selected_camera(), device.id)
        self.assertEqual(
            self.client.post(
                url, {"camera_id": DEFAULT_CAMERA}, content_type="application/json"
            ).status_code,
            200,
        )

    def test_grouped_logs_and_legacy_rows_are_available_to_the_chart(self):
        labels = ["car", "person", "traffic light"]
        DetectionLog.record_labels(labels)
        DetectionLog.objects.create(
            message="识别到 traffic light", timestamp=timezone.now()
        )

        logs = self.client.get(reverse("get_logs")).json()["logs"]
        self.assertEqual(len(logs), 2)
        self.assertIn(
            "识别到 car、person、traffic light", [log["message"] for log in logs]
        )
        for period in ["day", "month"]:
            with self.subTest(period=period):
                stats = self.client.get(
                    reverse("api_detection_stats"), {"period": period}
                ).json()
                self.assertEqual(stats["labels"], labels)
                self.assertEqual(
                    {
                        label: sum(
                            row["counts"].get(label, 0) for row in stats["time_series"]
                        )
                        for label in labels
                    },
                    {"car": 1, "person": 1, "traffic light": 2},
                )
