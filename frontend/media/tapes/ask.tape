# A live, streamed answer (one paid request).
Output public/media/ask.webm
Output public/media/ask.mp4
Require codelens
Source media/tapes/settings.tape

Hide
Type 'cd "$DEMO_REPO" && export PS1="$ " && clear'
Enter
Show

Type 'codelens ask $SID "Which HTTP routes does this service expose, and where are they registered?"'
Sleep 400ms
Enter
Sleep 35s
