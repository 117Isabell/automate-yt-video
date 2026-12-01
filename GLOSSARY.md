# automate-yt-video

Turns material the creator uploads into short narrated videos that are published to their YouTube channel every weekday morning.

## Language

**Creator**:
The one person who owns the YouTube channel and uploads **Source material**.
_Avoid_: User, account

**Source material**:
A doc or a set of pictures the **Creator** uploads, from which one **Video** is made.
_Avoid_: Upload, input, content

**Queue**:
The ordered list of **Source material** waiting to become **Videos**, oldest first.
_Avoid_: Backlog, list

**Script**:
The narration text written by AI from one piece of **Source material**.
_Avoid_: Text, transcript

**Video**:
A slideshow of the **Source material**'s pictures with an AI voice reading the **Script**.
_Avoid_: Clip, movie

**Daily run**:
The scheduled job every weekday (Monday to Friday) at 9:00 Budapest time that takes the next item from the **Queue**, makes its **Video** and uploads it. It does nothing when the **Queue** is empty.
_Avoid_: Cron, job, publish

**Private upload**:
A **Video** uploaded to YouTube as Private, which the **Creator** reviews and makes Public by hand.
_Avoid_: Draft
