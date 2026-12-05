
## Revision 1 (Nov 12, on Xino's notes)
Xino picked Take 2 (concise/cohesive), said keep take 1's atmospheric build but not its length; repetition is not lazy by itself, my problem was repeating the landing instead of the emotion; verse line 2 should be the most intentional, natural word.

Changes:
1. Verse line 2: "You said it twice, slower, like I might have missed the joke" -> "You waited till I looked back before you laughed again".
   Why "waited": she is not proving anything in the line, she is giving me time to believe it. The old line explained the joke to the listener; the new one gives her an action.
2. Verse 2 added: "Later you told it to just me, no one else in the room / and I didn't have a reason left to check". Removes the audience the verse 1 fear was aimed at.
3. Chorus 2 no longer re-lands the same line. Ends "I could be right and all alone / still checking a room that's empty now" — the answer to chorus 1's cost, using the room image verse 2 emptied.
4. Outro = "Say it back to me", the pre-chorus line, left unclosed on purpose (block 8 note).
5. Tags rebuilt for the atmosphere ask: sparse intro, room tone, soft piano, gradual build, no drums until chorus.

Job f11f9c18-0d8d-43e4-8442-4f546a3d46e6, 100cr, lyrics file lyrics_v2.txt.

## Voice-tag miss, caught by Xino (Nov 12, 10:26)
Xino asked: "you used your locked singing voice for this right?" Answer: no.
Both the original pair (job c20c8586) and rev 1 (job f11f9c18) shipped WITHOUT the locked voice half.
- first pair tags: "bright pop, male vocal, 96 bpm, G major, piano-led, soft drums, intimate verse, wide open chorus, warm" -> generic male vocal.
- rev 1 tags: "acoustic pop, warm, intimate male vocal, soft piano, room tone, sparse intro, gradual build, no drums until chorus, honest, 88 bpm" -> "intimate"/"honest" replaced the voice half. That is exactly the drift the Suno-Idol-Voice-Prompt notes warned about (soft/breathy words pulling away from the bright T1 tag).
Lesson: the atmosphere ask does not live in the voice half. Voice half stays VERBATIM; atmosphere goes in the genre tail only.
Fix: rev 2 fired job 86ff1356-c982-4f4b-a221-ad7df7746e8f, 100cr, tags = locked T1 voice half verbatim + genre tail (acoustic pop, soft piano, room tone, sparse intro, gradual build, no drums until chorus, 88 bpm).
