"""Assess optical detail before deskew, sharpening or enlargement."""
import math
import cv2
import numpy as np


def issue(gray):
    h, w = gray.shape
    if min(w, h) < 24 or w*h < 2500:
        return "LOW_RESOLUTION", "Too few pixels to resolve label text. Move closer."
    scale = min(1., 1280 / max(w, h))
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = gray.shape
    low, high = np.percentile(gray, [.1, 99.9])
    if high < 55:
        return "TOO_DARK", "Use more even lighting without shadows."
    if low > 235:
        return "OVEREXPOSED", "Reduce glare and move away from direct flash."
    if high-low < 16:
        return "INSUFFICIENT_EVIDENCE", "No legible contrast. Include the complete printed label."
    # Compare high-frequency detail to stroke strength in local patches.
    lap = cv2.Laplacian(gray, cv2.CV_32F)
    grad = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    details = []
    for rows, edges in zip(np.array_split(lap, 5), np.array_split(grad, 5)):
        for patch, strokes in zip(np.array_split(rows, 5, axis=1), np.array_split(edges, 5, axis=1)):
            strength = float(np.mean(strokes**2))
            if strength > 250:
                details.append(float(patch.var()) / strength)
    threshold = .010 if max(w,h) > 750 else .016
    if not details or np.percentile(details, 75) < threshold:
        return "BLURRED", "Text edges are blurry. Hold steady and focus on the print."
    edges = cv2.Canny(gray, 55, 145)
    minimum = max(24, min(w,h)//5)
    segments = cv2.HoughLinesP(edges, 1, np.pi/180, minimum//2, minLineLength=minimum, maxLineGap=6)
    if segments is not None and len(segments) >= 4:
        angles = [abs((math.degrees(math.atan2(y2-y1, x2-x1))+45)%90-45)
                  for x1,y1,x2,y2 in segments.reshape(-1, 4)]
        if np.percentile(angles, 25) > 24:
            return "ANGLED_DISTORTED", "Hold the camera parallel to the package."
    if np.count_nonzero(edges) < max(40, gray.size*.0005):
        return "INSUFFICIENT_EVIDENCE", "Include the full label with the text in focus."
    return None


def failure(record):
    return dict(status="RETAKE_REQUIRED", image_id=record.image_id, side=record.side.value,
                issue=record.quality.quality_condition.value, reason=record.quality.retake_reason,
                action="Retake this side in focus with the complete label visible.")
