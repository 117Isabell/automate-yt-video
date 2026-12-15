# Batch lessons get a page on the creator's website

The creator wanted to share each lesson's slides with students, not only the video. The Batch run now publishes a Lesson page on the creator's existing Next.js site on Vercel (`language_site`), and the email carries the video link and the page link instead of attaching the Deck.

The flow writes the page as data, not code: one commit through GitHub's API adds `content/lessons/<course>/<lesson>.json` and the slides as JPEG pictures under `public/lesson-files/`, and the site has one page template that reads them. Vercel builds on every push to `main`, so nothing new runs or is paid for, and no clone of the site is needed on the laptop. A fine-grained token limited to that one repo is the only new secret.

Slides are pictures of the Deck (the same LibreOffice rendering the Video uses) rather than an embedded PowerPoint viewer, which would need a public file link and a third-party service. Publishing happens after the YouTube upload and never fails the run, because the Video is already uploaded; a problem is reported in the email and can be retried by hand.

OneNote was considered too; it stores images against the creator's small free storage, so if it is added later it gets only a title and the two links.
