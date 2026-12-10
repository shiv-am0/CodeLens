# The API section was generated off-camera by record.sh, so this run is a cache hit
# and the video shows the saved answer instead of a long wait.
Output public/media/analyze.webm
Output public/media/analyze.mp4
Require codelens
Source media/tapes/settings.tape

Hide
Type 'cd "$DEMO_REPO" && export PS1="$ " && clear'
Enter
Show

Type 'codelens analyze $SID --section api'
Sleep 400ms
Enter
Sleep 2s
Type 'codelens show $SID api --offline'
Sleep 400ms
Enter
Sleep 12s
