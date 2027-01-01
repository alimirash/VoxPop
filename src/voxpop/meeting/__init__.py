"""Meeting Mode: durable multi-source recordings with editable transcripts.

This package is intentionally independent of the dictation controller.  Audio is
written by capture workers, while transcription, diarization and correction
operate on the stored session and never hold a live capture open.
"""
