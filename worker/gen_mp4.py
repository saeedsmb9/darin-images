import sys,subprocess,imageio_ffmpeg
# usage: gen_mp4.py <in.webm> <out.mp4>  → H.264 + AAC, yuv420p, faststart (accepted by Instagram, TikTok, Snapchat, X)
ff=imageio_ffmpeg.get_ffmpeg_exe()
subprocess.run([ff,'-y','-loglevel','error','-i',sys.argv[1],'-r','30','-c:v','libx264','-preset','medium','-crf','21','-pix_fmt','yuv420p','-profile:v','high','-c:a','aac','-b:a','128k','-ar','48000','-movflags','+faststart',sys.argv[2]],check=True)
print('ok')
