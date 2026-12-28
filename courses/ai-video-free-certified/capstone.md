# Capstone guide: your animated episode

Make a 60 to 75-second episode with your own characters, and leave with a pipeline for the next one. Work through this with the [Day 6](notebooks/day-06-bible-and-animatic.ipynb) and [Day 7](notebooks/day-07-capstone-episode.ipynb) notebooks open.

**Curious what paid tools would cost?** Put your film's length into the [cost calculator](../ai-video-certified/calculator.html).

**Time:** about 6 to 7 hours over two days. **Cost:** $0, using ChatGPT Plus or Google Flow for pictures and Google Flow for clips. Prefer to make clips from code? The [paid edition](../ai-video-certified/capstone.md) costs about $12 to $17.

**The allowance:** Google Flow gave 50 free credits a day when read on 2026-12-28, and a Veo 3.1 Lite clip costs 10. That is five clips a day, with no saving up. Eight shots therefore need **two days**, which is why the shoot starts on the evening of Day 6.

## Choose your path

| | A · Animated short-series | B · Short story for kids |
|---|---|---|
| Best if | You like dialogue and want a broad audience | You want a calm, clear, finished piece |
| Voice | Each character speaks, with a fixed voice added in the edit | One narrator |
| Hardest part | Lines that sound like each character | Simple words that are not dull |
| YouTube setting | General audience, if it is truly for everyone | Made for kids |
| Set in Day 6 | `PATH = "A"` | `PATH = "B"` |

Steps marked **A** or **B** are for that path only.

---

## Part 1 · Story (90 minutes)

**1. Write one sentence.** *[Name], who wants [goal], must [action], but [flaw or obstacle].*
Sample: *Juno, a snail who delivers every letter, must take one to the Moon, but she will not ask for help.*

**2. Build two characters.** For each, write:
- species or type, and size compared with an everyday object
- three colours, and one detail you can count ("three brown swirls")
- one want and one flaw

Use animals, robots, toys or creatures. Video tools often refuse realistic children. Never use characters that belong to someone else.
- **A:** give them small, hidden or absent mouths. Free tools do not match lips to a voice you add later.

**3. Write eight shots.** One action each, 7 to 8 seconds long.

| Shot | Job |
|---|---|
| 1 | Hook: something odd, at once |
| 2 | The friend doubts, or the problem appears |
| 3 | They set off |
| 4 | It goes wrong |
| 5 | A choice you can see, without words |
| 6 | The flaw is faced |
| 7 | The biggest picture of the film |
| 8 | A quiet answer that changes how shot 1 looks |

**4. Write the words.**
- **A:** one speaker per shot, at most 13 to 15 words. Leave at least three shots without dialogue.
- **B:** at most 16 words per shot. Use sounds and repetition ("slide, slide, slide"). Say what happens, and let the picture show how it feels.

**5. Use Claude as a critic, not a ghostwriter.** Paste your bible and shots with this prompt:

> Find the weakest shot, the first moment a viewer could stop watching, and any ending that comes from luck instead of character. Suggest one fix for each. Do not rewrite the whole thing.

**6. Put it in the notebook.** Fill in `BIBLE` and `EPISODE` on Day 6 and run the script check until it passes.

## Part 2 · Look (60 to 90 minutes, about 12 pictures)

**7. Write one style sentence.** Name the materials, line, light and palette. Do not name a studio or an artist. This sentence never changes again.

**8. Make character sheets.** Make two or three per character. Reject any sheet whose views disagree with each other. If ChatGPT pauses you, carry on in Google Flow, where pictures cost 0 credits.

**9. Make each place, empty.**

**10. Make a still for every shot.** Compare each with the sheets and fix the text, not only the picture.

## Part 3 · Animatic (45 minutes)

**11. Run the animatic cell.** You get the whole episode in stills with voices and music.

**12. Show it to one person and say nothing.** Ask them to retell it. Fix the shots where they hesitate.
- **B:** show a parent first. Is anything frightening, unkind or confusing?

**13. Make one screen test** of your lead in Google Flow. This is clip 1 of today's five.
- **A:** listen to the voices in the animatic. If one is wrong, use a different voice name in the bible.
- If the character fails, fix the sheet and test again before Day 7.

**14. Save the plan.** This writes `episode-1.json`.

## Part 4 · Shoot (90 to 120 minutes over two days)

**15. Run Day 7 in practice mode once.** It finds slips in your plan.

**16. Go live on the evening of Day 6.** Run Steps 1 to 4 of Day 7. Every shot becomes a **job card** in `studio_out/todo/`: the prompt, the opening picture, and the exact name to save the download under.

**17. Make the first clip, and watch it at full size.** A fault in the style sentence would repeat eight times. Then make three more with today's remaining credits:
1. Open [Google Flow](https://flow.google.com) outside 2 to 5 PM UTC, when free video can be blocked.
2. Choose Video, then Frames, and drag in `start-frame.png`.
3. Pick **Veo 3.1 Lite**, 16:9, 8 seconds, **one output**. Check that it says 10 credits.
4. Paste the prompt from `card.txt` and generate.
5. Download the clip and save it in `studio_out/inbox/` under the name on the card.

**On Day 7, make the other four**, run the cell again, and review each strip for these faults, in this order: wrong character, extra limbs, missing action, wrong place, unwanted speech or text.

**18. Decide shot by shot.**

| What you see | Do this |
|---|---|
| Good from second 2 onwards | Trim it |
| Right idea, one bad moment | One more take |
| Two failed takes | Simplify the action, or change the camera |
| Character looks different | Fix the opening picture. The clip can only copy what it shows |
| Refused by the safety check | Change the wording or the design. Do not try to trick it |
| Out of credits | Send one shot to Hugging Face with `VIA["04-stop"] = "huggingface"`, or wait a day |

**19. Stop when the story works.** Do not open extra accounts for more credits: the terms do not allow it, and you could lose the account that holds your work.

## Part 5 · Finish (60 minutes)

**20. Run the finishing cells:** cut, voice, music, captions, end card.

**21. Run the computer checks:** size, length, sound, loudness and black gaps.

**22. Answer the five human questions truthfully.** They start as "TO DO" for a reason. The notebook also refuses to say "ready" while a stand-in is left in the film.

## Part 6 · Publish (30 minutes)

**23. Package:** thumbnail with at most four words, a 9:16 cut that ends on an open question, and `upload.json`.

**24. Set the audience.** Use [YouTube's test](https://support.google.com/youtube/answer/9528076).
- **B:** a story for children is made for kids. There will be no comments and no end screen, so the end card has to invite people back.
- **A:** cartoon animals alone do not make a video "for kids", but simple language and themes can. Judge the finished film.

**25. Set the AI label.** YouTube does not ask for one on [fully animated work](https://support.google.com/youtube/answer/14328491). Label it if any part looks or sounds real.

**26. Read the terms of every tool you used.** Step 10 of the notebook lists them. We found no ban on commercial use for Google Flow, but no explicit yes either. The [free-tool reports](../ai-video-certified/research/free/google_flow.md) quote the clauses.

**27. Upload as unlisted.** Watch it on a phone, then publish.

---

## Mark your work

| | Points |
|---|---|
| A stranger can retell the story | 30 |
| Characters match their sheets in every shot | 25 |
| Sound: voice clear, music under it, no jumps | 15 |
| The world and characters are clearly your own | 15 |
| Honest package: audience, label, title, thumbnail | 15 |

70 or more is a pass. Below that, fix the lowest row first.

## The next four weeks

| Week | Do | Measure |
|---|---|---|
| 1 | Publish episode 1 and the vertical cut | Where do viewers leave? |
| 2 | Write episodes 2 and 3 with different problems, places and endings | Could you mix up the plots? If so, rewrite |
| 3 | Make and publish episode 2 | Hours per finished minute, against episode 1 |
| 4 | Make episode 3, then review all three | Which shot types keep failing? Drop them from the show |

Then decide on the channel plan. You will have three episodes, real working hours and real viewers, instead of someone else's income claim.
