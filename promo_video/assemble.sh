#!/bin/bash
# Assemble the final MedVision promo: concat segments, mix VO + ducked music, mux.
set -e
FF=/tmp/venv/lib/python3.11/site-packages/imageio_ffmpeg/binaries/ffmpeg-linux-x86_64-v9.0.2
cd /home/user/MedVision

# 1. concat video segments
rm -f /tmp/concat.txt
for f in promo_video/segments/*.mp4; do echo "file '$PWD/$f'" >> /tmp/concat.txt; done
$FF -y -loglevel error -f concat -safe 0 -i /tmp/concat.txt -c copy /tmp/video_all.mp4
echo "concat ok: $(du -h /tmp/video_all.mp4 | cut -f1)"

# 2. mix audio: music sidechain-ducked under VO, then mux
$FF -y -loglevel error \
  -i /tmp/video_all.mp4 \
  -i promo_video/audio/music.wav \
  -i promo_video/audio/vo.wav \
  -filter_complex "\
[2:a]aformat=channel_layouts=stereo,volume=1.15,asplit=2[voa][vob];\
[1:a]aformat=channel_layouts=stereo,volume=0.9[m];\
[m][voa]sidechaincompress=threshold=0.045:ratio=9:attack=18:release=420[duck];\
[vob][duck]amix=inputs=2:duration=longest:normalize=0[mix];\
[mix]alimiter=limit=0.95:level=false[aout]" \
  -map 0:v -map "[aout]" \
  -c:v copy -c:a aac -b:a 192k \
  -shortest -movflags +faststart \
  promo_video/medvision_promo.mp4
echo "final ok"
$FF -i promo_video/medvision_promo.mp4 2>&1 | grep -E "Duration|Stream"
