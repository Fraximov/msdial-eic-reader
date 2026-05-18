import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from msdial_eic_reader import MsdialEicArchive


def _spot_bytes(rt: float, mz: float, peaks: list[tuple[int, float, float, float, list[tuple[float, float]]]]) -> bytes:
    payload = bytearray()
    payload.extend(struct.pack("<ffffBi", rt, 0.0, mz, -1.0, 0, len(peaks)))
    for file_id, top, left, right, points in peaks:
        payload.extend(struct.pack("<iifff", file_id, len(points), top, left, right))
        for x, intensity in points:
            payload.extend(struct.pack("<ff", x, intensity))
    return bytes(payload)


def _write_css1_archive(path: Path, spots: list[bytes]) -> None:
    header_size = 10 + 4 + len(spots) * 8
    offset = header_size
    pointers = []
    for spot in spots:
        pointers.append(offset)
        offset += len(spot)

    payload = bytearray(b"CSS1\x00\x00\x00\x00\x00\x00")
    payload.extend(struct.pack("<i", len(spots)))
    for pointer in pointers:
        payload.extend(struct.pack("<q", pointer))
    for spot in spots:
        payload.extend(spot)
    path.write_bytes(bytes(payload))


class MsdialEicArchiveTests(unittest.TestCase):
    def test_reads_summary_without_reading_spot_payload(self) -> None:
        with TemporaryDirectory() as tmpdir:
            archive_path = Path(tmpdir) / "AlignResult-test.EIC.aef"
            _write_css1_archive(
                archive_path,
                [
                    _spot_bytes(4.2, 101.1, [(0, 4.2, 4.0, 4.4, [(4.0, 10.0), (4.1, 20.0)])]),
                    _spot_bytes(7.5, 202.2, [(1, 7.5, 7.2, 7.8, [(7.2, 100.0), (7.5, 200.0)])]),
                ],
            )

            self.assertEqual(MsdialEicArchive(archive_path).summary(), {"version": "CSS1", "feature_count": 2})

    def test_reads_one_feature_by_zero_based_index(self) -> None:
        with TemporaryDirectory() as tmpdir:
            archive_path = Path(tmpdir) / "AlignResult-test.EIC.aef"
            _write_css1_archive(
                archive_path,
                [
                    _spot_bytes(4.2, 101.1, [(0, 4.2, 4.0, 4.4, [(4.0, 10.0)])]),
                    _spot_bytes(7.5, 202.2, [(1, 7.5, 7.2, 7.8, [(7.2, 100.0), (7.5, 200.0)])]),
                ],
            )

            spot = MsdialEicArchive(archive_path).read_feature(1)
            self.assertEqual(spot["version"], "CSS1")
            self.assertEqual(spot["feature_count"], 2)
            self.assertEqual(spot["feature_index"], 1)
            self.assertAlmostEqual(spot["center"]["rt"], 7.5)
            self.assertAlmostEqual(spot["center"]["mz"], 202.2, places=3)
            self.assertEqual(spot["peaks"][0]["file_id"], 1)
            self.assertEqual(spot["peaks"][0]["point_count"], 2)

    def test_downsamples_long_trace_and_keeps_last_point(self) -> None:
        with TemporaryDirectory() as tmpdir:
            archive_path = Path(tmpdir) / "AlignResult-test.EIC.aef"
            points = [(float(index), float(index * 10)) for index in range(10)]
            _write_css1_archive(archive_path, [_spot_bytes(1.0, 100.0, [(0, 1.0, 0.0, 9.0, points)])])

            peak = MsdialEicArchive(archive_path).read_feature(0, max_points_per_trace=3)["peaks"][0]
            self.assertEqual(peak["point_count"], 10)
            self.assertLessEqual(peak["returned_point_count"], 4)
            self.assertEqual(peak["points"][-1], {"x": 9.0, "intensity": 90.0})

    def test_reads_feature_window(self) -> None:
        with TemporaryDirectory() as tmpdir:
            archive_path = Path(tmpdir) / "AlignResult-test.EIC.aef"
            _write_css1_archive(
                archive_path,
                [
                    _spot_bytes(1.0, 100.0, [(0, 1.0, 0.8, 1.2, [(1.0, 10.0)])]),
                    _spot_bytes(2.0, 200.0, [(0, 2.0, 1.8, 2.2, [(2.0, 20.0)])]),
                    _spot_bytes(3.0, 300.0, [(0, 3.0, 2.8, 3.2, [(3.0, 30.0)])]),
                ],
            )

            window = MsdialEicArchive(archive_path).read_window(1, 5)
            self.assertEqual(window["returned_count"], 2)
            self.assertEqual([item["index"] for item in window["features"]], [1, 2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
