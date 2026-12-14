# The Batch run is a separate flow that makes a deck first

Sometimes the creator wants videos now, without waiting for the weekday Queue. The Batch run is its own n8n flow with its own form, Batch queue and Batch done archive, so the Daily run and its Queue stay exactly as they are and the Batch run can be reused any time.

It makes a PowerPoint deck first (sent to the creator in the one email at the end, with the YouTube link; Scribd has no simple upload API) and the video shows that deck's own slides, drawn by LibreOffice, so the deck and the video always look the same. python-pptx writes the deck; LibreOffice and pdftoppm (both free) turn it into pictures.

Only one video is made at a time on the laptop: the Batch run waits for the Daily run's making lock, and a Daily run that starts while a batch video is being made says "busy" and is caught up at the next hourly check.
