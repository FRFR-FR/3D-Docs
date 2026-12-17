#!/usr/bin/env python3
"""Build a rights-labelled meme image archive plus a separate MCU discovery index.

Downloads only image results returned by Openverse and Wikimedia Commons with
explicit licence metadata. MCU film/TV footage is NOT downloaded: this creates
a searchable reference index (including YARN/GIPHY search links) for manual
rights review. Fair use is a legal determination, not a blanket download licence.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus
import requests

OPENVERSE = "https://api.openverse.org/v1/images/"
COMMONS = "https://commons.wikimedia.org/w/api.php"
UA = "3D-Docs-MemeArchive/1.0 (research and personal media catalog)"
ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-sa"}
MAX_DOWNLOAD_BYTES = 30 * 1024 * 1024
PAGE_SIZE = 50
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA})

MEME_SEEDS = [
"internet meme","meme template","reaction meme","reaction image","confused meme",
"confused math lady meme","Nazaré Confusa meme","confused Nick Young meme",
"suspicious dog meme","side eye dog meme","black man laptop meme",
"man explaining computer meme","white man explaining to black man at laptop meme",
"distracted boyfriend meme","drake hotline bling meme","woman yelling at cat meme",
"this is fine dog meme","Doge meme","Grumpy Cat meme","Bad Luck Brian meme",
"Success Kid meme","Hide the Pain Harold meme","Roll Safe meme","expanding brain meme",
"change my mind meme","two buttons meme","blinking white guy meme","surprised Pikachu meme",
"mocking SpongeBob meme","Crying Michael Jordan meme","Disaster Girl meme",
"overly attached girlfriend meme","Ancient Aliens meme","Philosoraptor meme",
"one does not simply meme","Kermit tea meme","Arthur fist meme","is this a pigeon meme",
"galaxy brain meme","SpongeBob Imma Head Out meme","Leonardo DiCaprio cheers meme",
"hard to swallow pills meme","epic handshake meme","always has been meme",
"Among Us emergency meeting meme","Gru plan meme","trade offer meme",
"swole doge cheems meme","bonk doge meme","coffin dance meme","stonks meme",
"not stonks meme","woman pointing meme","laughing Leo meme","confused Travolta meme",
"awkward penguin meme","crying laughing reaction meme","facepalm meme",
"facepalm Picard meme","Michael Scott reaction meme","Dwight Schrute meme",
"Jim Halpert camera meme","office reaction meme","Parks and Recreation meme",
"Community reaction meme","Brooklyn Nine-Nine meme","The Simpsons meme template",
"Futurama meme","Shrek meme","SpongeBob meme template","minion meme",
"cat reaction meme","dog reaction meme","animal reaction meme","skeleton waiting meme",
"skeleton dancing meme","NPC meme","woman calculating meme","math equations confusion meme",
"thinking meme","confused person reaction meme","suspicious look reaction meme",
"side eye reaction image","guy pointing at laptop meme","two men looking at computer meme",
"explaining something at computer meme","man at computer confused meme",
"black guy at computer reaction meme","guy in office explaining meme",
"technology confusion meme","surprised reaction image","angry reaction image",
"sad reaction image","happy reaction image","disbelief reaction meme",
"awkward reaction meme","awkward smile meme","skeptical dog photo",
"suspicious looking dog","side eye animal photo","funny reaction face",
"classic internet meme image","viral meme template","caption meme template",
"four panel meme","comic reaction meme","before and after meme",
"expectation vs reality meme","starter pack meme","me and the boys meme",
"nobody meme","nobody absolutely nobody meme","POV meme","when you meme",
"how it started how it is going meme",
"modern problems require modern solutions meme","woman yelling at cat template",
"Drake meme template","Distracted Boyfriend template","Nazaré math meme template",
"Nick Young question marks template","Doge reaction template","suspicious dog reaction template",
"funny dog side eye","skeptical dog looking sideways","math lady reaction image",
"confused woman mathematics meme","man explaining to another man at computer meme",
"black man sitting at computer with white man explaining meme"
]

KNOWN_MEMES = [
("Nazaré Confusa / confused math lady","woman overlaid with equations; math confusion"),
("Confused Nick Young","basketball player reaction with question marks"),
("Suspicious dog / side-eye dog","dog looking sideways with a doubtful expression"),
("Laptop explanation meme (user-described)","black man at laptop with white man explaining/pointing"),
("Distracted Boyfriend","three-person street photograph meme"),
("Drake Hotline Bling","two-panel approval/disapproval reaction"),
("Woman Yelling at a Cat","two-panel shouting woman and seated cat"),
("This Is Fine","cartoon dog in a burning room"),("Doge","Shiba Inu dog reaction meme"),
("Grumpy Cat","frowning cat reaction"),("Bad Luck Brian","school portrait with unlucky captions"),
("Success Kid","small child fist-pump photograph"),
("Hide the Pain Harold","man smiling through discomfort"),
("Roll Safe","man tapping his temple"),
("Expanding Brain","four-stage brain comparison"),
("Change My Mind","man seated behind a sign"),
("Two Buttons","sweating character choosing between buttons"),
("Blinking White Guy","man blinking in surprise"),
("Surprised Pikachu","surprised animated character reaction"),
("Mocking SpongeBob","alternating-case mocking caption"),
("Crying Michael Jordan","basketball player crying face"),
("Disaster Girl","girl smiling with fire in the background"),
("Overly Attached Girlfriend","wide-eyed selfie reaction"),
("Ancient Aliens","pundit gesturing with a question"),
("Philosoraptor","dinosaur asking philosophical questions"),
("One Does Not Simply","fantasy character reaction"),("Kermit Sipping Tea","frog sipping tea"),
("Arthur Fist","cartoon clenched fist"),("Is This a Pigeon?","character misidentifying a butterfly"),
("Galaxy Brain","ascending brain comparison"),("Leonardo DiCaprio Cheers","actor raising a glass"),
("Hard to Swallow Pills","pill-shaped advice meme"),("Epic Handshake","two muscular arms clasping"),
("Always Has Been","two astronauts in space"),("Among Us Emergency Meeting","game meeting reaction"),
("Gru's Plan","four-panel presentation board"),("Trade Offer","one person offers and receives"),
("Swole Doge vs Cheems","two dog comparison"),("Stonks","stock-market meme character")
]


# Modern/current meme coverage. These are searchable reference records; files are
# only downloaded when the provider exposes a direct image and declared licence.
MODERN_MEME_DATA = [
    ("2026", "Punch the Monkey", "Animal reaction meme: baby macaque clinging to an orangutan plush.", "https://meme.com/meme-of-the-year/2026", "Punch the Monkey monkey plush meme"),
    ("2026", "Gucci Morty", "Surreal Rick and Morty-inspired luxury/flex meme format.", "https://meme.com/meme-of-the-year/2026", "Gucci Morty meme template"),
    ("2026", "La Peace", "A 2026 viral meme format; retain source-specific visual variants.", "https://meme.com/meme-of-the-year/2026", "La Peace meme template"),
    ("2026", "Hi, I Was Just Born", "Newborn/innocent reaction and caption format.", "https://meme.com/meme-of-the-year/2026", "Hi I Was Just Born meme"),
    ("2026", "Cortisol Level", "Stress-level / cortisol reaction format.", "https://meme.com/meme-of-the-year/2026", "Cortisol Level meme"),
    ("2026", "It's Me, It's Verity", "Character/personality reaction format.", "https://meme.com/meme-of-the-year/2026", "Its Me Its Verity meme"),
    ("2026", "He Tryna Ignore It", "Ignoring an obvious situation or temptation reaction format.", "https://meme.com/meme-of-the-year/2026", "He Tryna Ignore It meme"),
    ("2026", "Dictator Mbappe", "Footballer edit/reaction format.", "https://meme.com/meme-of-the-year/2026", "Dictator Mbappe meme"),
    ("2026", "Huss Huss Huss", "Short-form audio/character meme and caption format.", "https://meme.com/meme-of-the-year/2026", "Huss Huss Huss meme"),
    ("2026", "Thragg and the Viltrumites Panel", "Invincible comic panel / power-scaling reaction format.", "https://meme.com/meme-of-the-year/2026", "Thragg Viltrumites panel meme"),
    ("2026", "Does He Know?", "Suspicion/knowledge-check reaction format.", "https://memegician.ai/memes-of-2026", "Does He Know meme template"),
    ("2026", "Chill Guy", "Relaxed dog-like character used for calm/unbothered reactions.", "https://memegician.ai/memes-of-2026", "Chill Guy meme template"),
    ("2026", "Ben Affleck Smoking", "Live-action celebrity reaction image for exhaustion or resignation.", "https://memegician.ai/memes-of-2026", "Ben Affleck Smoking meme"),
    ("2026", "Absolute Cinema", "Hands-raised film reaction / cinematic praise format.", "https://memegician.ai/memes-of-2026", "Absolute Cinema meme"),
    ("2026", "First Time?", "Two-character reaction format for recurring situations.", "https://memegician.ai/memes-of-2026", "First Time meme template"),
    ("2026", "Crying Cat", "Cat face reaction image for sadness or disappointment.", "https://memegician.ai/memes-of-2026", "Crying Cat meme"),
    ("2026", "SpongeBob Handcuffs", "SpongeBob reaction frame used for restraint/being caught jokes.", "https://memegician.ai/memes-of-2026", "SpongeBob Handcuffs meme"),
    ("2026", "Gigachad", "Hyper-confident face/reaction format.", "https://memegician.ai/memes-of-2026", "Gigachad meme"),
    ("2026", "Jarvis", "Jarvis reaction/edit format.", "https://memegician.ai/memes-of-2026", "Jarvis meme template"),
    ("2026", "Elmo Fire", "Elmo surrounded by flames; chaos reaction format.", "https://memegician.ai/memes-of-2026", "Elmo Fire meme"),
    ("2026", "Thousand-Yard Stare", "Blank, distant stare reaction image.", "https://memegician.ai/memes-of-2026", "Thousand Yard Stare meme"),
    ("2026", "Bugs Bunny No", "Bugs Bunny refusal/rejection reaction format.", "https://memegician.ai/memes-of-2026", "Bugs Bunny No meme"),
    ("2026", "Sad Hamster", "Small hamster sadness / emotional reaction format.", "https://memegician.ai/memes-of-2026", "Sad Hamster meme"),
    ("2026", "Neuron Activation", "Brain/pleasure response reaction format.", "https://memegician.ai/memes-of-2026", "Neuron Activation meme"),
    ("2026", "What Does He Even Do?", "Confused reaction to a person's role or job.", "https://memegician.ai/memes-of-2026", "What Does He Even Do meme"),
    ("2026", "Druski Hands Up", "Comedian Druski reaction pose.", "https://memegician.ai/memes-of-2026", "Druski Hands Up meme"),
    ("2026", "Eminem Throw", "Eminem live-action reaction/throwing format.", "https://memegician.ai/memes-of-2026", "Eminem Throw meme"),
    ("2026", "I Am Once Again Asking", "Repeated request / appeal caption format.", "https://memegician.ai/memes-of-2026", "I Am Once Again Asking meme"),
    ("2026", "You Guys Are Getting Paid?", "Surprised comparison / missing-out reaction format.", "https://memegician.ai/memes-of-2026", "You Guys Are Getting Paid meme"),
    ("2026", "Why Would I Deceive You?", "Elizabeth Holmes deadpan side-glance reaction with the quoted caption.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Why Would I Deceive You Elizabeth Holmes meme"),
    ("2026", "Two Doors, One Obvious Choice", "Two-door TikTok choice format.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Two Doors One Obvious Choice meme"),
    ("2026", "Sincere's Bent Wrist", "Love Island contestant seated with a bent wrist / confused expression.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Sinceres Bent Wrist meme"),
    ("2026", "By Da Way It's Anna Kone", "Two-woman deadpan social interaction format.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "By Da Way Anna Kone meme"),
    ("2026", "Speed Trying Not to Laugh", "IShowSpeed close-up trying to hold back laughter.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Speed Trying Not to Laugh meme"),
    ("2026", "Concerned Turtle", "Wide-eyed animated turtle reaction from Over the Hedge.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Concerned Turtle meme"),
    ("2026", "2027 Will Definitely Be My Year", "Annual new-year optimism list with prior years crossed out.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "2027 Will Definitely Be My Year meme"),
    ("2026", "Ultra Zoom Woman Face", "Close-up Roblox avatar face reaction.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Ultra Zoom Woman Face meme"),
    ("2026", "Nicky Hilton and the Lobster Salad", "Podcast reaction / lobster salad quote format.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Nicky Hilton Lobster Salad meme"),
    ("2026", "The PR Team's Newest Intern", "Golden retriever beside toy typewriter.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "PR Teams Newest Intern dog meme"),
    ("2026", "AI Karen", "AI interviewer persona / uncanny video reaction format.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "AI Karen meme"),
    ("2026", "Scubaaaa", "Nick Wilde low-resolution scuba dance reaction GIF.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Scubaaaa Nick Wilde gif meme"),
    ("2026", "I'm So Happy", "Exaggerated yellow smiley with terror behind the eyes.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Im So Happy meme"),
    ("2026", "Six Sevennnnnn", "6-7 number gesture meme / short-form reaction.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Six Seven meme"),
    ("2026", "The Dog That Threw Hands", "Brown dog hunched over with paws raised like a boxer.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Dog That Threw Hands meme"),
    ("2026", "Hey Cass?", "Concerned woman asking 'Hey, Cass? I have a quick question for you.'", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Hey Cass meme"),
    ("2026", "Sincere or Insincere?", "Thoughtful close-up reaction from Love Island context.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Sincere or Insincere meme"),
    ("2026", "Golden Retriever's Nasty Side-Eye", "LIVE-ACTION golden/brown dog sitting in a car and giving a judgemental sideways glance; priority match for the user's raised-eyebrow dog description.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Golden Retriever Nasty Side Eye dog car meme"),
    ("2026", "Yes, Chef?", "Jeremy Allen White / The Bear reaction pose.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Yes Chef Jeremy Allen White meme"),
    ("2026", "She Had No Idea They Were Going to Play in Her Face", "SpongeBob worker/fish walking toward a doorway.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "She Had No Idea They Were Going To Play In Her Face meme"),
    ("2026", "Happy Mom", "Happy mother in kitchen reaction format.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Happy Mom kitchen meme"),
    ("2026", "Don't Mind Me… Just Collecting Evidence", "Woman holding compact camera as a group-chat evidence joke.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Collecting Evidence meme"),
    ("2026", "To Sleep… or Scroll?", "Animated Barbie: Princess and the Pauper phone-scrolling edit.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "To Sleep or Scroll meme"),
    ("2026", "Fortnite Pirate Token", "Fortnite rare token reaction / chest-opening meme.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Fortnite Pirate Token meme"),
    ("2026", "Get 'Em Banned", "Peloton instructor Kendall Toole's reaction clip and quote.", "https://www.bu.edu/articles/2026/26-defining-memes-of-2026/", "Get Em Banned meme"),
    ("2025", "Six Seven / 67 Kid", "Number chant and hand-gesture short-form meme.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Six Seven 67 Kid meme"),
    ("2025", "Aura Farming", "Performative coolness / aura-building clips and edits.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Aura Farming meme"),
    ("2025", "Japanese Salarywoman Saori Araki", "Photo reaction of Saori Araki holding a folder and making a face.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Saori Araki salarywoman meme"),
    ("2025", "Clanker", "AI/robot insult meme and robot reaction edits.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Clanker meme"),
    ("2025", "Totr", "Bizarre brainrot / SpongeBob short-form edit format.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Totr meme"),
    ("2025", "Meet Potential Man", "Potential Man character / expectation-versus-reality reaction.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Meet Potential Man meme"),
    ("2025", "White Rabbit / Time Is Running Out", "White rabbit time-running-out imagery and caption format.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "White Rabbit Time Is Running Out meme"),
    ("2025", "Eye of Rah", "Surreal eye / brainrot visual format.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Eye of Rah meme"),
    ("2025", "Cooked Dog", "Dog reaction image / cooked-dog phrasing.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Cooked Dog meme"),
    ("2025", "Everything Rhymes with Grug", "Absurd rhyming/brainrot phrase format.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Everything Rhymes With Grug meme"),
    ("2025", "Slerf", "Sleepy sloth meme born from a developer error.", "https://giveupinternet.com/?era=2020s&shown=1464&sort=Most+entries", "Slerf sloth meme"),
    ("2025", "Italian Brainrot", "AI-generated absurdist character and nonsense-name meme family.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Italian Brainrot meme"),
    ("2025", "Tung Tung Tung Sahur", "Wooden drum character / brainrot meme.", "https://knowyourmeme.com/editorials/poll/meme-of-the-year-the-top-20-memes-of-2025", "Tung Tung Tung Sahur meme"),
    ("2025", "Performative Male", "Mocking performative masculinity trend and image edits.", "https://memeidea.com/memes-of-2025/", "Performative Male meme"),
    ("2025", "Jet2 Holiday", "Holiday promo audio used over chaotic or disappointing clips.", "https://www.napoleoncat.com/blog/trending-memes/", "Jet2 Holiday meme"),
    ("2024", "Moo Deng", "Baby pygmy hippopotamus reaction images and clips.", "https://knowyourmeme.com/memes/moo-deng", "Moo Deng hippo meme"),
    ("2024", "Hawk Tuah", "Street-interview soundbite / reaction format.", "https://knowyourmeme.com/memes/hawk-tuah-girl", "Hawk Tuah meme"),
    ("2024", "Brat Summer", "Neon-green album-cover / brat summer caption style.", "https://knowyourmeme.com/memes/brat-summer", "Brat Summer meme"),
    ("2024", "Man in Finance", "Short-form song/chant about dating someone in finance.", "https://knowyourmeme.com/memes/man-in-finance", "Man in Finance meme"),
    ("2024", "Very Demure, Very Mindful", "Deadpan 'very demure, very mindful' caption format.", "https://knowyourmeme.com/memes/very-demure-very-mindful", "Very Demure Very Mindful meme"),
    ("2024", "Low Taper Fade", "Streamer/Ninja low taper fade haircut joke.", "https://knowyourmeme.com/memes/low-taper-fade", "Low Taper Fade meme"),
    ("2024", "Pedro Pedro", "Pedro raccoon / dancing animal short-form meme.", "https://knowyourmeme.com/memes/pedro-raccoon", "Pedro Pedro raccoon meme"),
    ("2024", "We Got X Before GTA 6", "Comparison caption about an unlikely event happening before GTA 6.", "https://knowyourmeme.com/memes/we-got-x-before-gta-6", "We Got X Before GTA 6 meme"),
    ("2024", "English or Spanish?", "Short-form challenge phrase and reaction edits.", "https://knowyourmeme.com/memes/english-or-spanish", "English or Spanish meme"),
    ("2024", "Gen Z Stare", "Blank stare reaction associated with Gen Z workplace/social media discourse.", "https://knowyourmeme.com/memes/gen-z-stare", "Gen Z Stare meme"),
    ("2024", "Chill Guy", "Unbothered dog-like cartoon character; include current recaptions.", "https://knowyourmeme.com/memes/chill-guy-my-new-character", "Chill Guy meme"),
    ("2023", "Girl Dinner", "Casual snack plate / dinner caption format.", "https://knowyourmeme.com/memes/girl-dinner", "Girl Dinner meme"),
    ("2023", "Girl Math", "Mock accounting logic used to justify purchases.", "https://knowyourmeme.com/memes/girl-math", "Girl Math meme"),
    ("2023", "Roman Empire", "How often do you think about the Roman Empire question format.", "https://knowyourmeme.com/memes/roman-empire", "Roman Empire meme"),
    ("2023", "Grimace Shake", "Purple milkshake horror-comedy reaction format.", "https://knowyourmeme.com/memes/grimace-shake", "Grimace Shake meme"),
    ("2023", "Barbenheimer", "Barbie/Oppenheimer double-feature mashup meme.", "https://knowyourmeme.com/memes/barbenheimer", "Barbenheimer meme"),
    ("2023", "NPC Livestream", "Streamer repeating scripted reactions / gifts in loop.", "https://knowyourmeme.com/memes/npc-streams", "NPC livestream meme"),
    ("2023", "Rizz", "Charisma / flirting slang reaction and caption format.", "https://knowyourmeme.com/memes/rizz", "Rizz meme"),
    ("2023", "Skibidi Toilet", "Animated head-in-toilet absurdist web-series meme.", "https://knowyourmeme.com/memes/skibidi-toilet", "Skibidi Toilet meme"),
    ("2026", "GTA 5 (2013) vs GTA VI (2026)", "Side-by-side comparison format contrasting the older GTA V with the anticipated/current GTA VI release.", "https://www.memebuilder.ai/new-memes", "GTA 5 (2013) vs GTA VI (2026) meme template"),
    ("2026", "Lucia Will Appreciate This", "GTA VI character-reaction caption format built around Lucia and something being appreciated.", "https://www.memebuilder.ai/new-memes", "Lucia Will Appreciate This meme template"),
    ("2026", "Bolloré Giflé", "French-language reaction format using a slap / sharp-reaction image; preserve original-language caption variants.", "https://www.memebuilder.ai/new-memes", "Bolloré Giflé meme template"),
    ("2026", "Jensen with Spy", "Jensen Huang image-edit/reaction format involving a spy or hidden observer.", "https://www.memebuilder.ai/new-memes", "Jensen with Spy meme template"),
    ("2026", "FAHHHHHH", "Short-form vocal reaction / exaggerated shock caption format.", "https://www.memebuilder.ai/new-memes", "FAHHHHHH meme template"),
    ("2026", "Things To Say", "Fill-in or prompt-based caption template for things to say in a particular situation.", "https://www.memebuilder.ai/new-memes", "Things To Say meme template"),
    ("2026", "Tom Pearl Impressed", "Tom Pearl impressed facial-expression reaction template.", "https://www.memebuilder.ai/new-memes", "Tom Pearl Impressed meme template"),
    ("2026", "He Ate Them (Blank)", "Blank-caption reaction template built around the phrase 'He ate them'.", "https://www.memebuilder.ai/new-memes", "He Ate Them (Blank) meme template"),
    ("2026", "Dr Doom Aura", "Doctor Doom edits and aura / intimidating-presence reaction format.", "https://www.memebuilder.ai/new-memes", "Dr Doom Aura meme template"),
    ("2026", "O Algo Impressed", "Impressed-reaction image or caption format indexed under the phrase 'O Algo'.", "https://www.memebuilder.ai/new-memes", "O Algo Impressed meme template"),
    ("2026", "Paws at You", "Cute animal reaction template with paws directed toward the viewer.", "https://www.memebuilder.ai/new-memes", "Paws at You meme template"),
    ("2026", "The Key", "Minimalist key-object image/caption format; keep the source image variant with the label.", "https://www.memebuilder.ai/new-memes", "The Key meme template"),
    ("2026", "Private Property", "Warning-sign / ownership caption format used as a reaction template.", "https://www.memebuilder.ai/new-memes", "Private Property meme template"),
    ("2026", "Some of You May Die (Jensen Huang)", "Jensen Huang reaction edit paired with the 'some of you may die' quote-format caption.", "https://www.memebuilder.ai/new-memes", "Some of You May Die (Jensen Huang) meme template"),
    ("2026", "To Me, My X-Men", "X-Men assembly / calling-the-team caption and reaction format.", "https://www.memebuilder.ai/new-memes", "To Me, My X-Men meme template"),
    ("2026", "Why the Burger Speakin", "Absurd food-reaction caption format centred on a burger appearing to speak.", "https://www.memebuilder.ai/new-memes", "Why the Burger Speakin meme template"),
    ("2026", "Annoyed Baboon", "Live-action baboon facial-expression reaction image for irritation or disbelief.", "https://www.memebuilder.ai/new-memes", "Annoyed Baboon meme template"),
    ("2026", "Sentry Mog", "Sentry character edit / mogging comparison format.", "https://www.memebuilder.ai/new-memes", "Sentry Mog meme template"),
    ("2026", "Jensen Huang and Mary Huang Caught", "Two-person public-event image used as a caught-in-the-moment reaction format.", "https://www.memebuilder.ai/new-memes", "Jensen Huang and Mary Huang Caught meme template"),
    ("2026", "State?", "Single-word question caption template for bewildered or contextless reactions.", "https://www.memebuilder.ai/new-memes", "State? meme template"),
    ("2026", "Hypergamy", "Dating/social-status commentary caption format; retain contextual source labels.", "https://www.memebuilder.ai/new-memes", "Hypergamy meme template"),
    ("2026", "Robert Pattinson as Chris Hansen", "Robert Pattinson edit using the Chris Hansen / To Catch a Predator reaction framing.", "https://www.memebuilder.ai/new-memes", "Robert Pattinson as Chris Hansen meme template"),
    ("2026", "Red Arrow Pointing to Circle", "Image-edit format using a conspicuous red arrow and circle to highlight an object or detail.", "https://www.memebuilder.ai/new-memes", "Red Arrow Pointing to Circle meme template"),
    ("2026", "Tung Tung Tung Didy", "Tung Tung Tung Sahur spin-off / sound-alike brainrot edit format.", "https://www.memebuilder.ai/new-memes", "Tung Tung Tung Didy meme template"),
    ("2026", "Nathan Fielder Elizabeth Holmes", "Deadpan Nathan Fielder / Elizabeth Holmes reaction and edit format.", "https://www.memebuilder.ai/new-memes", "Nathan Fielder Elizabeth Holmes meme template"),
    ("2026", "Clark Backrooms", "Backrooms-style liminal-space edit or caption format featuring Clark.", "https://www.memebuilder.ai/new-memes", "Clark Backrooms meme template"),
    ("2026", "X Will Return in Avengers Doomsday", "Marvel-style end-card caption format promising that an unexpected person or thing will return.", "https://www.memebuilder.ai/new-memes", "X Will Return in Avengers Doomsday meme template"),
    ("2026", "Tom Pearl Has a Snack", "Tom Pearl snack-time reaction image and caption format.", "https://www.memebuilder.ai/new-memes", "Tom Pearl Has a Snack meme template"),
    ("2026", "Rumplestiltskin", "Rumplestiltskin character reaction / name-based caption format.", "https://www.memebuilder.ai/new-memes", "Rumplestiltskin meme template"),
    ("2026", "Flying Tesla Roadster", "Flying-car / Tesla Roadster image-edit format used for futuristic or absurd claims.", "https://www.memebuilder.ai/new-memes", "Flying Tesla Roadster meme template"),
    ("2026", "Fat Verity", "Verity character/persona edit used as a reaction image.", "https://www.memebuilder.ai/new-memes", "Fat Verity meme template"),
    ("2026", "Did You Say Potential (Blank)", "Blank-caption format built around a question about potential.", "https://www.memebuilder.ai/new-memes", "Did You Say Potential (Blank) meme template"),
    ("2026", "Biddy Blas", "Short-form character / sound-based reaction format indexed as Biddy Blas.", "https://www.memebuilder.ai/new-memes", "Biddy Blas meme template"),
    ("2026", "Walang Kanin Buseng", "Filipino-language phrase/audio reaction template; preserve original spelling and variants.", "https://www.memebuilder.ai/new-memes", "Walang Kanin Buseng meme template"),
    ("2026", "Peak Life Events", "Life-event ranking / caption format for unusually memorable milestones.", "https://www.memebuilder.ai/new-memes", "Peak Life Events meme template"),
    ("2026", "Tiptoe Rumplestiltskin", "Tiptoeing character / stealth reaction edit associated with Rumplestiltskin.", "https://www.memebuilder.ai/new-memes", "Tiptoe Rumplestiltskin meme template"),
    ("2026", "Patrick Jane", "Patrick Jane character reaction / edit template.", "https://www.memebuilder.ai/new-memes", "Patrick Jane meme template"),
    ("2026", "Yao Ming Crying", "Yao Ming crying or laughing-crying face reaction image.", "https://www.memebuilder.ai/new-memes", "Yao Ming Crying meme template"),
    ("2026", "0 Days Since...", "Workplace-style incident counter caption template, reset to zero after a mishap.", "https://www.memebuilder.ai/new-memes", "0 Days Since... meme template"),
    ("2026", "Lanterns Interrogation", "Lanterns series interrogation scene used as a reaction or dramatic-question template.", "https://www.memebuilder.ai/new-memes", "Lanterns Interrogation meme template"),
    ("2026", "I Like It In Here", "Room / place reaction caption format using the phrase 'I like it in here'.", "https://www.memebuilder.ai/new-memes", "I Like It In Here meme template"),
    ("2026", "Somebody Get These Beggars Outta Here", "Dismissive crowd-reaction caption format using the quoted phrase.", "https://www.memebuilder.ai/new-memes", "Somebody Get These Beggars Outta Here meme template"),
    ("2026", "Fairs Verity", "Verity character reaction/edit format.", "https://www.memebuilder.ai/new-memes", "Fairs Verity meme template"),
    ("2026", "Matt Damon Meme", "Matt Damon facial-expression / film-still reaction template; specific image variants are to be indexed separately.", "https://www.memebuilder.ai/new-memes", "Matt Damon Meme meme template"),
    ("2026", "Primetime Pattinson", "Robert Pattinson reaction/edit format under the Primetime Pattinson label.", "https://www.memebuilder.ai/new-memes", "Primetime Pattinson meme template"),
    ("2026", "Superintelligence Luncheon Seating Chart", "Satirical seating-chart diagram and caption format about a superintelligence-themed gathering.", "https://www.memebuilder.ai/new-memes", "Superintelligence Luncheon Seating Chart meme template"),
    ("2026", "Alex Karp The Reporter", "Alex Karp interview / reporter reaction image format.", "https://www.memebuilder.ai/new-memes", "Alex Karp The Reporter meme template"),
    ("2026", "SpaceX Starship V3 Funny Shape", "SpaceX Starship V3 visual-comparison or shape-reaction meme format.", "https://www.memebuilder.ai/new-memes", "SpaceX Starship V3 Funny Shape meme template"),
    ("2026", "Avengers Cast in a Movie Theater", "Group-reaction format showing the Avengers cast in a cinema setting.", "https://www.memebuilder.ai/new-memes", "Avengers Cast in a Movie Theater meme template"),
    ("2026", "Jimothy", "Character/name-based reaction image or caption format using 'Jimothy'.", "https://www.memebuilder.ai/new-memes", "Jimothy meme template"),
    ("2026", "Meta Muse Jolly Mascot", "Mascot reaction / character edit associated with Meta Muse.", "https://www.memebuilder.ai/new-memes", "Meta Muse Jolly Mascot meme template"),
    ("2026", "Jax, Look, I Know We Don't Get Along But...", "Dialogue-caption template beginning with the phrase 'Jax, look, I know we don't get along but'.", "https://www.memebuilder.ai/new-memes", "Jax, Look, I Know We Don't Get Along But... meme template"),
    ("2026", "Tom Cruise Digger Old Age Makeup", "Tom Cruise film-makeup still used for age / transformation comparisons.", "https://www.memebuilder.ai/new-memes", "Tom Cruise Digger Old Age Makeup meme template"),
    ("2026", "DeeJay Dallas Wide Eyes", "DeeJay Dallas wide-eyed facial-expression reaction template.", "https://www.memebuilder.ai/new-memes", "DeeJay Dallas Wide Eyes meme template"),
    ("2026", "Jean Phil Stare", "Jean Phil blank-stare reaction image / edit.", "https://www.memebuilder.ai/new-memes", "Jean Phil Stare meme template"),
    ("2026", "Brett Adcock Figure AI Robot Army", "Figure AI robot lineup image used for robot-army / future-tech reaction jokes.", "https://www.memebuilder.ai/new-memes", "Brett Adcock Figure AI Robot Army meme template"),
    ("2026", "Confused John Cena", "John Cena confused facial-expression reaction template.", "https://www.memebuilder.ai/new-memes", "Confused John Cena meme template"),
    ("2026", "Symbiote Making Me Do Things", "Symbiote / Venom-style caption template for impulses or actions attributed to an outside force.", "https://www.memebuilder.ai/new-memes", "Symbiote Making Me Do Things meme template"),
    ("2026", "Creepy Old Woman Waiting For It", "Creepy older-woman character reaction image used for waiting / anticipation captions.", "https://www.memebuilder.ai/new-memes", "Creepy Old Woman Waiting For It meme template"),
    ("2026", "Odysseus Waking Up to Athena Hungover", "Mythological character reaction format depicting Odysseus waking up to Athena after a chaotic night.", "https://www.memebuilder.ai/new-memes", "Odysseus Waking Up to Athena Hungover meme template"),
    ("2026", "Distraught Odysseus", "Odysseus distressed facial-expression / reaction template.", "https://www.memebuilder.ai/new-memes", "Distraught Odysseus meme template"),
    ("2026", "Hatsune Miku vs Old Man", "Hatsune Miku-versus-old-man comparison or confrontation edit.", "https://www.memebuilder.ai/new-memes", "Hatsune Miku vs Old Man meme template"),
    ("2026", "Mads Mikkelsen Archer Stare", "Mads Mikkelsen character / Archer-style intense-stare reaction template.", "https://www.memebuilder.ai/new-memes", "Mads Mikkelsen Archer Stare meme template"),
    ("2026", "Pookie Drake", "Drake edit / affectionate nickname caption format using 'Pookie Drake'.", "https://www.memebuilder.ai/new-memes", "Pookie Drake meme template"),
    ("2026", "Happy Dog Sad Dog", "Two-image dog contrast format pairing happy and sad dog expressions.", "https://www.memebuilder.ai/new-memes", "Happy Dog Sad Dog meme template"),
    ("2026", "Sims Burglar Tiptoe", "The Sims burglar / sneaking tiptoe character animation used for stealth captions.", "https://www.memebuilder.ai/new-memes", "Sims Burglar Tiptoe meme template"),
    ("2026", "Woman Pointing at Clowns", "Woman pointing toward clowns reaction / comparison format.", "https://www.memebuilder.ai/new-memes", "Woman Pointing at Clowns meme template"),
    ("2026", "Madison Beer Touchdown Celebration", "Madison Beer touchdown-celebration reaction image or edit.", "https://www.memebuilder.ai/new-memes", "Madison Beer Touchdown Celebration meme template"),
    ("2026", "Guy Reading a Book on iPhone Duo", "Two-person tech/product comparison format involving a man reading a book and an iPhone Duo.", "https://www.memebuilder.ai/new-memes", "Guy Reading a Book on iPhone Duo meme template"),
    ("2026", "John Ternus Presenting iPhone Duo", "John Ternus product-presentation reaction image tied to the iPhone Duo format.", "https://www.memebuilder.ai/new-memes", "John Ternus Presenting iPhone Duo meme template"),
    ("2026", "T-Rex Fighting Sharks", "Absurd dinosaur-versus-sharks comparison or action edit.", "https://www.memebuilder.ai/new-memes", "T-Rex Fighting Sharks meme template"),
    ("2026", "Haaland Chasing", "Erling Haaland chase / pursuit reaction clip or edit.", "https://www.memebuilder.ai/new-memes", "Haaland Chasing meme template"),
    ("2026", "Zhang Ziyu Height Comparison", "Height-comparison image format featuring basketball player Zhang Ziyu.", "https://www.memebuilder.ai/new-memes", "Zhang Ziyu Height Comparison meme template"),
    ("2026", "Alicent Hightower Side-Eye", "Alicent Hightower sideways glance from House of the Dragon used as a skeptical reaction.", "https://www.memebuilder.ai/new-memes", "Alicent Hightower Side-Eye meme template"),
    ("2026", "Trainer With Massage Gun to the Head", "Sports/training scene in which a trainer uses a massage gun near a person's head, used as a surreal reaction.", "https://www.memebuilder.ai/new-memes", "Trainer With Massage Gun to the Head meme template"),
    ("2026", "Du bist gut genug", "German-language reassurance / affirmation phrase used as a caption meme.", "https://www.memebuilder.ai/new-memes", "Du bist gut genug meme template"),
    ("2026", "Jannik Sinner's Creepy Smile", "Jannik Sinner unusual smile / expression used as a reaction image.", "https://www.memebuilder.ai/new-memes", "Jannik Sinner's Creepy Smile meme template"),
    ("2026", "Tom Cruise and Anne Hathaway Announcement", "Tom Cruise and Anne Hathaway announcement image / public-event reaction format.", "https://www.memebuilder.ai/new-memes", "Tom Cruise and Anne Hathaway Announcement meme template"),
    ("2026", "Matt Damon Odyssey Screaming", "Matt Damon screaming still from The Odyssey used as a reaction template.", "https://www.memebuilder.ai/new-memes", "Matt Damon Odyssey Screaming meme template"),
    ("2026", "Kyle Chandler", "Kyle Chandler film / television reaction image template.", "https://www.memebuilder.ai/new-memes", "Kyle Chandler meme template"),
    ("2026", "Tom Cruise, I Think It's On", "Tom Cruise quote / reaction caption using 'I think it's on'.", "https://www.memebuilder.ai/new-memes", "Tom Cruise, I Think It's On meme template"),
    ("2026", "Tired Ash Ketchum Driving", "Ash Ketchum driving while visibly tired, used as a fatigue / long-journey reaction.", "https://www.memebuilder.ai/new-memes", "Tired Ash Ketchum Driving meme template"),
    ("2026", "Bald Ash Doomscrolling on a Toilet", "Bald Ash character edit sitting on a toilet and scrolling, used for doomscrolling jokes.", "https://www.memebuilder.ai/new-memes", "Bald Ash Doomscrolling on a Toilet meme template"),
    ("2026", "Are Ya Winning, Son?", "Parent checking on a child while gaming; resurfaced as a current reaction format.", "https://www.memebuilder.ai/new-memes", "Are Ya Winning, Son? meme template"),
    ("2026", "Obsession Movie", "Film-still / obsession reaction format associated with the movie title.", "https://www.memebuilder.ai/new-memes", "Obsession Movie meme template"),
    ("2026", "Daniel Huang Dream Job: Retirement", "Daniel Huang caption / image format about retirement being the dream job.", "https://www.memebuilder.ai/new-memes", "Daniel Huang Dream Job: Retirement meme template"),
    ("2026", "Lucia Worth the Wait", "GTA VI Lucia reaction / anticipation caption format.", "https://www.memebuilder.ai/new-memes", "Lucia Worth the Wait meme template"),
    ("2026", "Druski Peace Sign Stretcher", "Druski peace-sign pose in a stretcher scene used as an exaggerated reaction format.", "https://www.memebuilder.ai/new-memes", "Druski Peace Sign Stretcher meme template"),
    ("2026", "Monkey Deep in Thought", "Monkey close-up / contemplative animal reaction image.", "https://www.memebuilder.ai/new-memes", "Monkey Deep in Thought meme template"),
    ("2026", "The New Cure for Career Burnout: Clown School", "Satirical caption format about solving career burnout by attending clown school.", "https://www.memebuilder.ai/new-memes", "The New Cure for Career Burnout: Clown School meme template"),
    ("2026", "35mm IMAX 70mm", "Film-format / cinema-specification comparison caption used as a punchline.", "https://www.memebuilder.ai/new-memes", "35mm IMAX 70mm meme template"),
    ("2026", "Tired Ben Affleck", "Ben Affleck exhausted facial-expression reaction image; separate from the smoking photo format.", "https://www.memebuilder.ai/new-memes", "Tired Ben Affleck meme template"),
    ("2026", "Captain Price's Infamous Viral Haircut", "Captain Price hairstyle / video-game character haircut reaction edit.", "https://www.memebuilder.ai/new-memes", "Captain Price's Infamous Viral Haircut meme template"),
    ("2026", "Screaming Into Phone", "Person yelling into a phone as an exaggerated frustration reaction template.", "https://www.memebuilder.ai/new-memes", "Screaming Into Phone meme template"),
    ("2026", "Excuse Me Sir", "Short dialogue-caption format beginning with 'Excuse me, sir'.", "https://www.memebuilder.ai/new-memes", "Excuse Me Sir meme template"),
    ("2025", "Chicken Jockey", "Jack Black's emphatic Minecraft Movie delivery of 'Chicken Jockey' turned into a reaction sound and edit format.", "https://www.memebuilder.ai/new-memes", "Chicken Jockey meme template"),
    ("2025", "AI Baby Holding a Laugh", "AI-assisted baby-faced edit of a laughing person, used for uncanny baby-reaction captions.", "https://www.memebuilder.ai/new-memes", "AI Baby Holding a Laugh meme template"),
    ("2025", "Horse Race Tests", "Simple virtual horse-racing simulator format in which viewers choose favourites and react to the result.", "https://www.memebuilder.ai/new-memes", "Horse Race Tests meme template"),
    ("2025", "SDIYBT", "SpongeBob short-form sound / acronym meme format as documented in the 2025 year-end roundup.", "https://www.memebuilder.ai/new-memes", "SDIYBT meme template"),
    ("2025", "OK Garmin", "Garmin-related short-form audio / road-incident reaction format from the 2025 meme cycle.", "https://www.memebuilder.ai/new-memes", "OK Garmin meme template"),
]

# The two user-described assets get their own unmistakable aliases and search terms.
MEME_SEEDS.extend([query for _, _, _, _, query in MODERN_MEME_DATA])
# Load the separately published reference indexes so every catalogue batch
# can be searched by the next acquisition run.
for _index_name in (
    "expanded_meme_index.csv",
    "spongebob_meme_index.csv",
    "additional_meme_index.csv",
):
    try:
        with Path("assets/memes", _index_name).open(encoding="utf-8-sig", newline="") as _f:
            MEME_SEEDS.extend(
                row["search_query"]
                for row in csv.DictReader(_f)
                if row.get("search_query")
            )
    except FileNotFoundError:
        pass
MEME_SEEDS.extend([
    "Golden Retriever Nasty Side Eye meme dog in car 2026",
    "live action golden brown dog raised eyebrow suspicious side eye meme",
    "brown dog side eye raised eyebrow live action viral meme photo",
    "vet bill get a job brown dog side eye viral reaction",
    "two guys looking at laptop blue shirts meme reaction image",
    "two tech employees leaning over laptop reaction meme image",
    "I made a mistake two men laptop meme tech pair",
    "two men blue shirts laptop deadpan expression meme",
])
KNOWN_MEMES.extend([
    ("Golden Retriever's Nasty Side-Eye (2026)", "Live-action golden/brown dog sitting in a car and giving a judgemental sideways glance; priority match for the requested raised-eyebrow dog."),
    ("Brown Dog Raised-Eyebrow Side-Eye", "Live-action brown dog with a skeptical sideways glance and an eyebrow-like raised expression."),
    ("Vet Bill / Get a Job Brown Dog", "Live-action brown dog giving a suspicious side-eye when shown a vet bill; preserve as a separate related meme."),
    ("Two Guys Looking at Laptop — Blue-Shirt Tech Pair", "Two men in blue shirts leaning over a laptop with deadpan expressions; tentative match for the user's 'I made a mistake' tech-pair meme."),
    ("I Made a Mistake — Laptop Tech Pair (user description)", "Two tech employees examining a laptop; do not substitute a generic office meeting or unrelated workplace stock photo.")
])

MCU_TITLES = [
"Iron Man","The Incredible Hulk","Iron Man 2","Thor","Captain America The First Avenger",
"The Avengers","Iron Man 3","Thor The Dark World","Captain America The Winter Soldier",
"Guardians of the Galaxy","Avengers Age of Ultron","Ant-Man","Captain America Civil War",
"Doctor Strange","Guardians of the Galaxy Vol 2","Spider-Man Homecoming","Thor Ragnarok",
"Black Panther","Avengers Infinity War","Ant-Man and the Wasp","Captain Marvel",
"Avengers Endgame","Spider-Man Far From Home","WandaVision","The Falcon and the Winter Soldier",
"Loki","Black Widow","What If","Shang-Chi","Eternals","Hawkeye","Spider-Man No Way Home",
"Moon Knight","Doctor Strange in the Multiverse of Madness","Ms Marvel","Thor Love and Thunder",
"She-Hulk","Black Panther Wakanda Forever","The Guardians of the Galaxy Holiday Special",
"Ant-Man and the Wasp Quantumania","Secret Invasion","The Marvels","Echo",
"Deadpool and Wolverine","Agatha All Along","Captain America Brave New World","Thunderbolts",
"The Fantastic Four First Steps"
]
MCU_CHARACTERS = [
"Tony Stark","Steve Rogers","Thor","Bruce Banner","Natasha Romanoff","Clint Barton",
"Peter Parker","Doctor Strange","Wanda Maximoff","Loki","Thanos","Rocket Raccoon",
"Groot","Drax","Gamora","Nick Fury","Sam Wilson","Bucky Barnes","Scott Lang",
"Hope van Dyne","T'Challa","Shuri","Peter Quill","Mantis","Nebula","Carol Danvers",
"Yelena Belova","Daredevil","Deadpool","Wolverine","Agatha Harkness","America Chavez"
]
MCU_TERMS = [
"funny scene","iconic quote","reaction moment","meme moment","best one liner",
"angry reaction","confused reaction","shocked reaction","sarcastic line",
"explaining something","dramatic speech","argument scene","awkward moment",
"laughing scene","crying scene","surprised face","side eye reaction","pointing scene",
"epic entrance","battle quote","comedy clip","emotional scene","villain quote",
"hero speech","team moment","I am Iron Man","I love you 3000","Avengers assemble",
"I can do this all day","on your left","we have a Hulk","that's my secret","get help",
"perfectly balanced","I am inevitable","I understood that reference",
"dormammu I've come to bargain","language","he's a friend from work","what is grief",
"I am Groot","Wakanda forever","the hardest choices","earth's mightiest heroes",
"billionaire playboy philanthropist","I don't feel so good","we are groot",
"you should have gone for the head","somebody get this man a shield","whatever it takes",
"part of the journey is the end","I don't want to go","I am Mary Poppins y'all",
"flame on","I make this look good","I have been falling for 30 minutes"
]

def request_json(url: str, params: dict[str, Any], retries: int = 5) -> dict[str, Any] | None:
    for attempt in range(retries):
        try:
            r = SESSION.get(url, params=params, timeout=35)
            if r.status_code == 429:
                time.sleep(min(max(int(r.headers.get("Retry-After", "5")), 2), 60)); continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:
            if attempt == retries - 1:
                print(f"request failed: {url}: {exc}", file=sys.stderr); return None
            time.sleep(min(2 ** attempt, 20))
    return None

def is_broadly_reusable_license(code: str) -> bool:
    """True only for public-domain/CC0, CC BY and CC BY-SA licences."""
    c = (code or "").lower().replace("creative commons", "cc").replace(" ", "").replace("_", "-")
    if any(token in c for token in ("noncommercial", "non-commercial", "by-nc", "noderivatives", "no-derivatives", "by-nd", "allrightsreserved", "unknown")):
        return False
    if "cc0" in c or "publicdomain" in c or c == "pdm":
        return True
    if "by-sa" in c or "sharealike" in c:
        return True
    return (c in ("by", "ccby") or c.startswith(("by", "ccby"))) and "nc" not in c and "nd" not in c

def rights_class(code: str) -> str:
    c = (code or "").lower().replace("creative commons ", "").replace("cc ", "")
    if "cc0" in c or "public domain" in c or c == "pdm":
        return "PUBLIC_DOMAIN_OR_CC0_VERIFY_SOURCE"
    if "by-nc" in c or "noncommercial" in c:
        return "NONCOMMERCIAL_RESTRICTION_VERIFY_SOURCE"
    if "by-nd" in c or "no derivatives" in c:
        return "NO_DERIVATIVES_RESTRICTION_VERIFY_SOURCE"
    if "by-sa" in c or "share alike" in c:
        return "CC_BY_SA_ATTRIBUTION_AND_SHAREALIKE_VERIFY_SOURCE"
    if c == "by" or c.startswith("cc by"):
        return "CC_BY_ATTRIBUTION_REQUIRED_VERIFY_SOURCE"
    return "LICENCE_UNCLEAR_MANUAL_REVIEW"

def csv_write(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8"); return
    fields = list(dict.fromkeys(k for row in rows for k in row.keys()))
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def collect_openverse(seed: str, max_pages: int) -> list[dict[str, Any]]:
    rows = []
    for page in range(1, max_pages + 1):
        data = request_json(OPENVERSE, {
            "q": seed, "page": page, "page_size": PAGE_SIZE,
            "license": ",".join(sorted(ALLOWED_LICENSES)),
            "filter_dead": "true", "mature": "false"
        })
        if not data: break
        for x in data.get("results", []):
            code = (x.get("license") or "").lower()
            rows.append({
                "provider":"Openverse","provider_id":x.get("id",""),"label":seed,
                "title":x.get("title",""),"creator":x.get("creator",""),
                "creator_url":x.get("creator_url",""),"source_url":x.get("foreign_landing_url",""),
                "direct_url":x.get("url",""),"license":code,
                "license_version":x.get("license_version",""),"license_url":x.get("license_url",""),
                "attribution":x.get("attribution",""),"filetype":x.get("filetype",""),
                "filesize_reported":x.get("filesize",""),"rights_class":rights_class(code),
                "status":"CANDIDATE"
            })
        if page >= int(data.get("page_count",1)) or not data.get("results"): break
        time.sleep(0.25)
    return rows

def meta_value(meta: dict[str, Any], key: str) -> str:
    v = meta.get(key,{})
    raw = v.get("value","") if isinstance(v,dict) else v
    return re.sub(r"<[^>]+>"," ",str(raw or "")).strip()

def collect_commons(seed: str, max_pages: int) -> list[dict[str, Any]]:
    rows=[]; cont={}
    for _ in range(max_pages):
        params={"action":"query","format":"json","generator":"search","gsrsearch":seed,
            "gsrnamespace":6,"gsrlimit":50,"prop":"imageinfo",
            "iiprop":"url|extmetadata","iiurlwidth":1600}
        params.update(cont)
        data=request_json(COMMONS,params)
        if not data: break
        pages=data.get("query",{}).get("pages",{})
        for page in pages.values():
            info=(page.get("imageinfo") or [{}])[0]; meta=info.get("extmetadata") or {}
            code=meta_value(meta,"LicenseShortName") or "unknown"
            rows.append({
                "provider":"Wikimedia Commons","provider_id":str(page.get("pageid","")),
                "label":seed,"title":page.get("title",""),"creator":meta_value(meta,"Artist"),
                "creator_url":"","source_url":info.get("descriptionurl",""),
                "direct_url":info.get("thumburl") or info.get("url",""),"license":code,
                "license_version":"","license_url":meta_value(meta,"LicenseUrl"),
                "attribution":meta_value(meta,"Credit"),
                "filetype":Path(info.get("url","")).suffix.lstrip(".").lower(),
                "filesize_reported":info.get("size",""),"rights_class":rights_class(code),
                "status":"CANDIDATE"
            })
        cont=data.get("continue",{})
        if not cont: break
        time.sleep(0.2)
    return rows

def valid_image(data: bytes, content_type: str) -> str | None:
    ct=(content_type or "").lower()
    if data.startswith(b"\xff\xd8\xff"): return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"): return ".png"
    if data.startswith((b"GIF87a",b"GIF89a")): return ".gif"
    if data.startswith(b"RIFF") and data[8:12]==b"WEBP": return ".webp"
    if "image/jpeg" in ct: return ".jpg"
    if "image/png" in ct: return ".png"
    if "image/gif" in ct: return ".gif"
    if "image/webp" in ct: return ".webp"
    return None

def fetch_image(row: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    url=row.get("direct_url","")
    if not url.startswith("https://"):
        row["status"]="NO_HTTPS_DIRECT_URL"; return row
    try:
        with SESSION.get(url,stream=True,timeout=45) as r:
            r.raise_for_status(); ctype=r.headers.get("Content-Type","")
            chunks=[]; size=0
            for part in r.iter_content(1024*128):
                if not part: continue
                size+=len(part)
                if size>MAX_DOWNLOAD_BYTES:
                    row["status"]="SKIPPED_OVER_30MB"; return row
                chunks.append(part)
            payload=b"".join(chunks); ext=valid_image(payload,ctype)
            if not ext:
                row["status"]="NOT_A_SUPPORTED_IMAGE"; return row
            digest=hashlib.sha256(payload).hexdigest()
            target=out_dir/f"{digest[:20]}{ext}"
            if not target.exists(): target.write_bytes(payload)
            row.update({"file_path":str(target),"sha256":digest,
                        "size_bytes":len(payload),"status":"DOWNLOADED"})
    except Exception as exc:
        row["status"]="DOWNLOAD_FAILED"; row["error"]=str(exc)[:300]
    return row

def build_mcu_queries() -> list[dict[str,str]]:
    queries=[f"{title} Marvel MCU {term}" for title in MCU_TITLES for term in MCU_TERMS]
    queries += [f"{character} MCU Marvel {term}" for character in MCU_CHARACTERS for term in MCU_TERMS]
    seen=set(); output=[]
    for q in queries:
        if q.casefold() in seen: continue
        seen.add(q.casefold())
        output.append({
            "id":f"MCU-{len(output)+1:04d}","query":q,
            "yarn_search_url":"https://www.google.com/search?q="+quote_plus("site:yarn.co "+q),
            "giphy_search_url":"https://giphy.com/search/"+quote_plus(q).replace("+","-"),
            "record_type":"DISCOVERY_QUERY_NOT_VERIFIED_CLIP","media_file_included":"NO",
            "rights_status":"MANUAL_REVIEW_REQUIRED"
        })
        if len(output)>=1000: break
    return output

def build_modern_meme_refs() -> list[dict[str,str]]:
    rows = []
    for year, name, description, source_url, query in MODERN_MEME_DATA:
        rows.append({
            "year_or_era": year,
            "meme_name": name,
            "visual_or_format_description": description,
            "search_query": query,
            "research_source": source_url,
            "image_search_url": "https://openverse.org/search/image?q=" + quote_plus(query),
            "manual_rights_check": "YES",
            "download_policy": "DOWNLOAD_ONLY_IF_A_MATCH_HAS_A_DECLARED_REUSABLE_LICENSE"
        })
    return rows

def build_review_memes() -> list[dict[str,str]]:
    rows=[]
    for name,desc in KNOWN_MEMES:
        q=name+" meme template"
        rows.append({"label":name,"visual_description":desc,
            "catalogue_status":"REFERENCE_ONLY_NOT_DOWNLOADED_UNLESS_OPENLY_LICENSED_MATCH_FOUND",
            "manual_rights_check":"YES",
            "web_search_url":"https://www.google.com/search?q="+quote_plus(q),
            "openverse_search_url":"https://openverse.org/search/image?q="+quote_plus(q)})
    return rows

def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("--target",type=int,default=10000)
    ap.add_argument("--output",default="dist/meme-mcu-media-archive")
    ap.add_argument("--openverse-pages-per-seed",type=int,default=3)
    ap.add_argument("--commons-pages-per-seed",type=int,default=2)
    args=ap.parse_args()
    root=Path(args.output); image_dir=root/"meme_assets"/"images"
    image_dir.mkdir(parents=True,exist_ok=True)
    candidates_by_url={}; seeds=list(dict.fromkeys(MEME_SEEDS))
    print(f"Searching {len(seeds)} meme/reaction queries across Openverse and Wikimedia Commons.")
    for idx,seed in enumerate(seeds,1):
        print(f"[{idx}/{len(seeds)}] {seed}")
        for row in collect_openverse(seed,args.openverse_pages_per_seed):
            candidates_by_url.setdefault(row.get("direct_url") or f"ov:{row.get('provider_id')}",row)
        for row in collect_commons(seed,args.commons_pages_per_seed):
            candidates_by_url.setdefault(row.get("direct_url") or f"commons:{row.get('provider_id')}",row)
        if len(candidates_by_url)>=args.target*2: break
    candidates=list(candidates_by_url.values())
    licensed=[r for r in candidates if is_broadly_reusable_license(r.get("license",""))
              and r.get("direct_url","").startswith("https://")]
    print(f"Found {len(candidates)} unique candidates; attempting up to {args.target} downloads.")
    selected=licensed[:args.target]; completed=[]
    # Preserve every non-selected candidate in the manual-review catalogue.
    # Files with non-commercial or no-derivatives terms are not broadly reusable.
    selected_urls={r.get("direct_url","") for r in selected}
    for row in candidates:
        if row.get("direct_url","") not in selected_urls:
            pending=dict(row)
            if is_broadly_reusable_license(row.get("license","")):
                pending["status"]="NOT_DOWNLOADED_TARGET_LIMIT_OR_SOURCE_URL"
            else:
                pending["status"]="NOT_DOWNLOADED_LICENSE_RESTRICTED_OR_UNCLEAR_MANUAL_REVIEW"
            completed.append(pending)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures=[pool.submit(fetch_image,dict(row),image_dir) for row in selected]
        for future in as_completed(futures): completed.append(future.result())
    downloaded=[r for r in completed if r.get("status")=="DOWNLOADED"]
    mcu=build_mcu_queries(); review=build_review_memes(); modern=build_modern_meme_refs()
    stats={
        "target_meme_images":args.target,"downloaded_meme_images":len(downloaded),
        "unique_meme_candidates":len(candidates),"known_meme_references":len(review),
        "modern_meme_references":len(modern),
        "total_meme_reference_records":len(review)+len(modern),
        "mcu_discovery_queries":len(mcu),
        "downloaded_bytes":sum(int(x.get("size_bytes",0) or 0) for x in downloaded),
        "unique_providers":sorted({x.get("provider","") for x in candidates}),
        "rights_note":"Downloads are limited to public-domain/CC0, CC BY and CC BY-SA. Original source terms still require verification.",
        "mcu_note":"MCU discovery rows are search queries, not verified clips or downloaded footage."
    }
    csv_write(root/"meme_assets"/"meme_manifest.csv",downloaded)
    csv_write(root/"meme_assets"/"candidate_and_failed_downloads.csv",completed)
    csv_write(root/"meme_assets"/"known_meme_reference_index.csv",review)
    csv_write(root/"meme_assets"/"modern_meme_reference_index.csv",modern)
    (root/"meme_assets"/"modern_meme_reference_index.json").write_text(json.dumps(modern,indent=2),encoding="utf-8")
    csv_write(root/"MCU_CLIPS_AND_MEMES"/"mcu_discovery_index_1000.csv",mcu)
    (root/"MCU_CLIPS_AND_MEMES"/"README.md").write_text(
        "# MCU clips and memes — separate reference catalogue\n\n"
        "This index contains 1,000 search/discovery queries, **not 1,000 verified clips**. "
        "Each row links to YARN-indexed search results and GIPHY search results. No MCU movie "
        "or show footage is copied into this archive. YARN availability does not grant reuse "
        "rights. Review the underlying source, platform terms, and copyright status before use. "
        "A fair-use defence depends on the particular use and jurisdiction.\n",encoding="utf-8")
    (root/"ARCHIVE_STATS.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
    (root/"README.md").write_text(
        "# Meme and MCU media archive\n\n"
        f"- Meme image files successfully downloaded: **{stats['downloaded_meme_images']}**\n"
        f"- Unique candidate records discovered: **{stats['unique_meme_candidates']}**\n"
        f"- Known meme template references for manual checking: **{stats['known_meme_references']}**\n"
        f"- MCU discovery queries: **{stats['mcu_discovery_queries']}** (queries, not verified clips)\n"
        f"- Total downloaded image bytes: **{stats['downloaded_bytes']}**\n\n"
        "The modern 2023-2026 reference index is in meme_assets/modern_meme_reference_index.csv and JSON. "
        "Each downloaded image has a row in meme_assets/meme_manifest.csv with source, creator, "
        "licence, attribution, SHA-256 and local path. Source metadata must be checked against "
        "the original page. The MCU section is link-and-query-only; MCU footage is not bundled.\n",
        encoding="utf-8")
    archive=Path(args.output).with_suffix(".zip"); archive.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as zf:
        for item in root.rglob("*"):
            if item.is_file(): zf.write(item,item.relative_to(root.parent))
    print(json.dumps({**stats,"zip_path":str(archive),"zip_bytes":archive.stat().st_size},indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
