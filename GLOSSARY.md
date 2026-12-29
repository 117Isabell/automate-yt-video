# automate-yt-video

Turns material the creator uploads into short narrated videos that are published to their YouTube channel every weekday morning.

## Language

**Creator**:
The one person who owns the YouTube channel and uploads **Source material**: a Chinese teacher making lessons for Korean-speaking students.
_Avoid_: User, account

**Source material**:
A doc or a set of pictures the **Creator** uploads, from which one **Video** is made.
_Avoid_: Upload, input, content

**Queue**:
The ordered list of **Source material** waiting to become **Videos**, oldest first. An item that fails stays at the front for the next **Daily run**.
_Avoid_: Backlog, list

**Done archive**:
Where each piece of **Source material** goes, with its finished **Video**, once it has been uploaded.
_Avoid_: History, processed

**Lesson outline**:
The usual shape of a **Video** made from a list of hanzi: intro, read each hanzi, related vocab, how the hanzi connect, quick review. About 5 minutes for 12 hanzi.
_Avoid_: Template, format

**Lesson file**:
The structured version of one lesson (each hanzi with its pinyin, Korean meaning and sound, **Card picture** and vocab word, plus intro, connections and outro lines) from which a **Video** is made. Written by AI from **Source material**, or by hand.
_Avoid_: Lesson JSON, input file

**Script**:
The Chinese narration text written by AI from one piece of **Source material**, together with the **Video**'s title and description.
_Avoid_: Text, transcript

**Video**:
A widescreen slideshow, 1 to 3 minutes long, of the **Source material**'s pictures fading into each other (or **Text cards** when there are none), with an AI voice reading the **Script** and **Captions** on screen. A **Lesson outline** video runs about 5 minutes.
_Avoid_: Clip, movie

**Caption**:
The line of the **Script** being spoken, shown in simplified hanzi with pinyin above each character and a Korean translation underneath.
_Avoid_: Subtitle

**Text card**:
A designed slide showing a hanzi or word from the **Script** with its **Card picture**, used when the **Source material** has no pictures.
_Avoid_: Title card, text slide

**Card picture**:
What a card shows next to its hanzi or word: a **Drawing** for a medical word, an AI picture for any other word, or a free icon (OpenMoji) when there is neither.
_Avoid_: Image, illustration

**Drawing**:
A professional medical picture from Servier Medical Art, kept in the repo and chosen by name. AI pictures are never used for medical words.
_Avoid_: Diagram, medical icon

**Daily run**:
The scheduled job every weekday (Monday to Friday) at 9:00 Budapest time that takes the next item from the **Queue**, makes its **Video** and uploads it. If 9:00 is missed (laptop off), it runs at the first chance later that day, but never makes two **Videos** in one day. It does nothing when the **Queue** is empty. A queued item whose lesson has the same characters as one already in the **Done archive** (the same picture uploaded twice) is skipped: it goes to the **Done archive** without a **Video**, and the next item is made instead.
_Avoid_: Cron, job, publish

**Private upload**:
A **Video** uploaded to YouTube as Private, which the **Creator** reviews and makes Public by hand. The **Creator** gets an email when one is waiting.
_Avoid_: Draft

**Batch run**:
A run the **Creator** starts from the batch form when they want **Videos** now. Each piece of **Source material** becomes a **Deck** and then a **Video** of that **Deck**'s slides, uploaded as a **Private upload**; one email brings the **Creator** both. It has its own **Batch queue**, so the **Daily run** and its **Queue** are not touched.
_Avoid_: One-off, manual run

**Batch queue**:
The **Source material** waiting for the **Batch run**, oldest first. Separate from the **Queue**; finished items go to the batch done archive.
_Avoid_: Batch backlog

**Deck**:
The PowerPoint file the **Batch run** makes from a **Lesson file**: a title slide, one slide per hanzi with its pinyin, vocab word and example sentence, the connections, a review and a goodbye slide. The **Video** shows these same slides.
_Avoid_: Slides, presentation, PPT

**Lesson page**:
The page on the **Creator**'s website that the **Batch run** publishes for each lesson: the **Deck**'s slides, the **Video** and the word list, at `/lessons/<course>/<lesson>`. The email links to it.
_Avoid_: Post, blog entry

**Course**:
A group of **Lesson pages** on the website (for example Chinese for Doctors), chosen on the batch form.
_Avoid_: Category, series
