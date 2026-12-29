# Suron Ka Safar — queue setup

This is a safe first-stage queue validator. It does **not** generate music or upload to YouTube yet.

1. Add one UTF-8 .txt lyrics file per authorized song under `suron_queue/lyrics/`.
2. Add one row per song to `suron_queue/songs.csv`.
3. Set `rights_confirmed` to `yes` only when you have permission to use the lyrics and composition and, if supplied, the reference recording. Put the license/permission details in `license_note`.
4. Open Actions → **Suron Queue - Rights Check** → Run workflow.

Rows without the rights confirmation, license note, or lyrics file are skipped. This workflow never downloads recordings from unofficial sources. Publicly viewable does not mean licensed.

The 1993 example discussed in chat is not pre-filled as authorized: providing lyrics or a song title alone does not establish reproduction/adaptation rights.
