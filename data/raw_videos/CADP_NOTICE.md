# CADP practice clips (research / non-commercial)

Source: Car Accident Detection and Prediction (CADP) dataset — Shah et al.  
Drive release documented in the CADP Dataset Release README.  
Use is research / non-commercial only; not Vietnamese field CCTV.

## Files kept in this repo

| File | Role |
| --- | --- |
| `cadp_full_Ac4k5qc-fr0.mp4` | Fixed CAM01 night T-bone (~58 s). The VIVU demo reports `insufficient_evidence`. The exact intersection and surveyed control points are still unverified. |
| `cadp_full_08PPPXtzN4A.mp4` | MnDOT winter highway CCTV (~32 s). Metric unlock; no DRPF COLLISION pair in measured run. |
| `cadp_ytproxy_GpvLzopst8.mp4` | Sector 5 intersection CCTV (~61 s). COLLISION detected; cold-path rejected (track gap up to 71 frames). |
| `cadp_clip_axVjc_pacheco_crash.mp4` | F1 Libert Pacheco urban CCTV (~14 s extract). Metric + NEAR_MISS only in measured run; no COLLISION gate. |
| `cadp_clip_p8e_ptz423_crash.mp4` / `cadp_full_p8eC0tzGJYQ.mp4` | PTZ423 highway CCTV (extract 8–35 s). Both contain a slow-motion replay. The old output was withdrawn because its impact frame is in the replay and contact is unconfirmed. The showroom keeps frames 0–278. |
| `cadp_clip_9kj6_lannon_pileup.mp4` | US 41/45 @ Lannon Rd winter CCTV (CADP `9kj6f2iSkrI`, extract 5–75 s). Metric + COLLISION; cold rejected (track gaps). |
| `cadp_clip_l_eiP_overturn.mp4` | Highway CCTV (CADP `l_eiP8sk_KQ`, extract 310–430 s). **Cold-path result withdrawn.** At 50.24 s the truck had already overturned in all three snapshots, and the camera changed angle and zoomed. |
| `cadp_clip_n3Wfin_lannon_pileup.mp4` | US-41/45 Lannon Rd snow pile-up (CADP `n3WfinDhYtk`, extract 55–130 s). COLLISION seen; cold rejected (short window). |
| `cadp_clip_xWQg_aroma_ptz22.mp4` | Aroma red light PTZ-22 rainy intersection (CADP `xWQgF70Imy4`). COLLISION/NEAR_MISS; cold rejected (short window). |
| `cadp_clip_NQnq_i35_pileup.mp4` | I-35 @ E Lincoln Way winter pile-up (CADP `NQnqQ4Txe0s`, extract 90–210 s). **Cold-path result withdrawn.** No new impact is visible at 53.9 s. The camera clock advances from 12:37:59 to 12:38:49 in 10 seconds of playback (about 5×). |
| `cadp_full_hcSC-HittRM.mp4` | I-35 @ E Lincoln Way winter CCTV full (~18 min); provenance companion to NQnq extract. |
| `../labels/cadp/annotations_stage1.json` | Stage-1 temporal accident windows (labeled clip bounds). |
| `../labels/cadp/duration_segments.txt` | Segment duration metadata from CADP release. |

## Nguồn clip VIVU và tình trạng điểm đo

Clip `Ac4k5qc-fr0` được lấy qua CADP Stage-1. Video YouTube mang tên *Death crossroads and terrible accidents - recorded traffic camera*, do Vi Vu Channel đăng tháng 10/2017. Mô tả ghi đây là video tổng hợp từ Internet. Trong ảnh có mã `CAM01` và dấu thời gian `29-06-2017 03:45:53`. Trang video không cung cấp tên giao lộ, địa chỉ hoặc tọa độ camera. [Video YouTube](https://www.youtube.com/watch?v=Ac4k5qc-fr0)

Chưa xác minh được đúng giao lộ. Mẫu VIVU hiện có 0 điểm đo mặt đường (GCP). Để kiểm tra phép chiếu tại camera này cần 4 điểm dựng và 2 điểm kiểm tra độc lập, cùng nguồn tọa độ cho từng điểm. [Mẫu điểm đo](../calibrations/demo_cadp_vivu_tbone_gcp_template.json)

## Rejected / deleted after inspection

* `cadp_full_3BkEfTlLfoA.mp4` — indoor parking garage, not traffic crash.
* Tiny / wrong-view proxies under 1 MB and dashcam `0Nix` segments — not kept as cold-path candidates.
