"""Reader for MS-DIAL CSS1 aligned EIC archives.

The format is inferred from observed `AlignResult*.EIC.aef` files produced by
MS-DIAL 5. It is not an official MS-DIAL API and may change upstream.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import BinaryIO


class AefFormatError(ValueError):
    """Raised when an `.EIC.aef` archive cannot be decoded."""


class MsdialEicArchive:
    """Lazy reader for `AlignResult*.EIC.aef` archives."""

    VERSION_SIZE = 10
    SPOT_HEADER = struct.Struct("<ffffBi")
    PEAK_HEADER = struct.Struct("<iifff")
    POINT = struct.Struct("<ff")
    CHROM_X_TYPES = {
        0: "rt",
        1: "ri",
        2: "drift",
        3: "mz",
    }

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def summary(self) -> dict:
        """Return archive metadata without reading any feature payload."""

        with self.path.open("rb") as handle:
            version, pointers = self._read_header(handle)
        return {"version": version, "feature_count": len(pointers)}

    def read_feature(self, feature_index: int, *, max_points_per_trace: int = 900) -> dict:
        """Read one aligned feature by zero-based archive index."""

        with self.path.open("rb") as handle:
            version, pointers = self._read_header(handle)
            if feature_index < 0 or feature_index >= len(pointers):
                raise IndexError(f"feature index {feature_index} is outside the archive")
            handle.seek(pointers[feature_index])
            spot = self._read_spot(handle, max_points_per_trace=max_points_per_trace)
        return {"version": version, "feature_count": len(pointers), "feature_index": feature_index, **spot}

    def read_window(self, start: int, count: int, *, max_points_per_trace: int = 900) -> dict:
        """Read a contiguous window of aligned features."""

        if count <= 0:
            raise ValueError("count must be greater than zero")
        with self.path.open("rb") as handle:
            version, pointers = self._read_header(handle)
            if start < 0 or start >= len(pointers):
                raise IndexError(f"window start {start} is outside the archive")
            end = min(start + count, len(pointers))
            features = []
            for feature_index in range(start, end):
                handle.seek(pointers[feature_index])
                features.append(
                    {
                        "index": feature_index,
                        "spot": self._read_spot(handle, max_points_per_trace=max_points_per_trace),
                    }
                )
        return {
            "version": version,
            "feature_count": len(pointers),
            "start": start,
            "requested_count": count,
            "returned_count": len(features),
            "features": features,
        }

    def _read_header(self, handle: BinaryIO) -> tuple[str, list[int]]:
        version = self._read_exact(handle, self.VERSION_SIZE).decode("ascii", errors="replace").rstrip("\0")
        if version != "CSS1":
            raise AefFormatError(f"unsupported EIC archive version: {version or '<empty>'}")

        feature_count = struct.unpack("<i", self._read_exact(handle, 4))[0]
        if feature_count < 0:
            raise AefFormatError(f"invalid feature count: {feature_count}")

        pointers = []
        for _ in range(feature_count):
            pointer = struct.unpack("<q", self._read_exact(handle, 8))[0]
            if pointer < 0:
                raise AefFormatError(f"invalid negative feature pointer: {pointer}")
            pointers.append(pointer)
        return version, pointers

    def _read_spot(self, handle: BinaryIO, *, max_points_per_trace: int) -> dict:
        rt, ri, mz, drift, main_type_id, sample_count = self.SPOT_HEADER.unpack(
            self._read_exact(handle, self.SPOT_HEADER.size)
        )
        if sample_count < 0:
            raise AefFormatError(f"invalid sample count: {sample_count}")

        peaks = [self._read_peak(handle, max_points_per_trace=max_points_per_trace) for _ in range(sample_count)]
        return {
            "center": {
                "rt": rt,
                "ri": ri,
                "mz": mz,
                "drift": drift,
                "main_type": self.CHROM_X_TYPES.get(main_type_id, f"unknown_{main_type_id}"),
            },
            "trace_count": sample_count,
            "peaks": peaks,
        }

    def _read_peak(self, handle: BinaryIO, *, max_points_per_trace: int) -> dict:
        file_id, point_count, top, left, right = self.PEAK_HEADER.unpack(self._read_exact(handle, self.PEAK_HEADER.size))
        if point_count < 0:
            raise AefFormatError(f"invalid point count: {point_count}")

        points = [self.POINT.unpack(self._read_exact(handle, self.POINT.size)) for _ in range(point_count)]
        sampled_points = self._downsample_points(points, max_points_per_trace)
        return {
            "file_id": file_id,
            "point_count": point_count,
            "returned_point_count": len(sampled_points),
            "top": top,
            "left": left,
            "right": right,
            "points": [{"x": x, "intensity": intensity} for x, intensity in sampled_points],
        }

    @staticmethod
    def _downsample_points(points: list[tuple[float, float]], max_points: int) -> list[tuple[float, float]]:
        if max_points <= 0 or len(points) <= max_points:
            return points
        step = max(1, math.ceil(len(points) / max_points))
        sampled = points[::step]
        if sampled[-1] != points[-1]:
            sampled.append(points[-1])
        return sampled

    @staticmethod
    def _read_exact(handle: BinaryIO, size: int) -> bytes:
        data = handle.read(size)
        if len(data) != size:
            raise AefFormatError("unexpected end of EIC archive")
        return data
