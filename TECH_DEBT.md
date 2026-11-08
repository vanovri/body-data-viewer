# Technical debt: body-data-viewer

Crosschecked 2026-11-08 WIB. All code diffs below are proposal-only and have not changed production source. Source references and removed patch lines were checked against this working tree. Runtime speedups remain unmeasured unless evidence is explicitly cited.

Reviewed on 8 November 2026. References use one-based lines in the current production files. Every diff below is a proposal, not an applied production change. Priorities express local engineering risk, not a measured performance claim.

## P2: Avoid frame-dependent automatic rotation

Location: `viewer/dexa_body_twin.template.html:843`.

Automatic rotation advances a fixed angle per rendered frame. A 144 Hz display rotates faster than a 30 Hz display. Timestamp-based angular velocity makes that motion independent of frame cadence. The proposed rate preserves the nominal 60 Hz behavior.

Proposed before/after patch:

```diff
diff --git a/viewer/dexa_body_twin.template.html b/viewer/dexa_body_twin.template.html
--- a/viewer/dexa_body_twin.template.html
+++ b/viewer/dexa_body_twin.template.html
@@ -841,9 +841,13 @@
 
   // ---------------------------------------------------------------- loop
   var clock = 0;
-  function animate() {
+  var previousFrameTime = null;
+  function animate(now) {
+    now = Number.isFinite(now) ? now : performance.now();
+    var elapsed = previousFrameTime === null ? 0 : Math.min(0.1, Math.max(0, (now - previousFrameTime) / 1000));
+    previousFrameTime = now;
     requestAnimationFrame(animate);
-    if (autoRotate && !dragging) targetYaw += 0.0018;
+    if (autoRotate && !dragging) targetYaw += 0.108 * elapsed;
     yaw += (targetYaw - yaw) * 0.12;
     pitch += (targetPitch - pitch) * 0.12;
     distance += (targetDistance - distance) * 0.12;
```

Validation and tradeoffs: Use synthetic 30/60/144 Hz frame timestamps and compare accumulated yaw over equal durations. The 0.1-second cap avoids a large jump after suspension. Existing camera damping remains frame-dependent and should receive its own time-constant review before claiming full animation parity.

## P2: Normalize absent PDF text before joining pages

Location: `dexa_report_parser.py:106`.

The text join assumes every PDF page extraction returns a string. Normalizing an absent result to an empty string keeps the existing no-text validation in control and avoids an unrelated join TypeError when a reader/version returns None.

Proposed before/after patch:

```diff
diff --git a/dexa_report_parser.py b/dexa_report_parser.py
--- a/dexa_report_parser.py
+++ b/dexa_report_parser.py
@@ -103,6 +103,6 @@
     if path.stat().st_size>5_000_000:raise ValueError('PDF exceeds 5 MB')
     reader=PdfReader(path)
     if reader.is_encrypted or not 1<=len(reader.pages)<=3:raise ValueError('Only unencrypted 1-3-page template PDFs supported')
-    text='\n'.join(page.extract_text(extraction_mode='layout') for page in reader.pages)
+    text='\n'.join(page.extract_text(extraction_mode='layout') or '' for page in reader.pages)
     if not text.strip():raise ValueError('No extractable text; OCR is not provided')
     return text
```

Validation and tradeoffs: Mock a page extractor returning None and verify the no-extractable-text ValueError. Retain real fixture PDF/text parity. This handles an API boundary defensively and does not provide OCR.
