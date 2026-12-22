from src.evaluation.vivu_stage_diagnostics import summarize_vivu_stage_diagnostics


def test_merged_detection_matches_only_one_vehicle_and_later_loss_is_visible() -> None:
    left = (0, 0, 10, 10)
    right = (10, 0, 20, 10)
    merged = (0, 0, 20, 10)
    labels = {
        "reviewed": {0: {"timestamp_s": 0.0, "boxes": [left, right]}},
        "pending": [1],
    }
    bundle = {
        "timestamps": [0.0],
        "frames": [[]],
        "tracking_diagnostics": {
            0: {
                "detector": [merged],
                "tracker_input": [merged],
                "tracker_output": [],
                "quality_filtered_tracks": [],
                "pretracker_rejections": [],
            },
        },
    }

    report = summarize_vivu_stage_diagnostics(labels, bundle)

    assert report["reviewed_vehicle_boxes"] == 2
    assert report["pending_frame_indices"] == [1]
    assert report["stages"]["detector"]["matched_boxes"] == 1
    assert report["first_unmatched_stage_for_boxes_missing_in_3d"]["detector"] == 1
    assert report["first_unmatched_stage_for_boxes_missing_in_3d"]["tracker_output"] == 1
