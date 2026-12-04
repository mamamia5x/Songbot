const API_URL = "/predict";

const lyricsEl = document.getElementById("lyrics");
const backendEl = document.getElementById("backend-select");
const predictBtn = document.getElementById("predict-btn");
const clearBtn = document.getElementById("clear-btn");
const summaryEl = document.getElementById("summary");
const errorEl = document.getElementById("error");
const genreEl = document.getElementById("genre-results");
const decadeEl = document.getElementById("decade-results");

function barsHtml(items) {
  return items
    .map(({ label, score }) => {
      const pct = (score * 100).toFixed(1);
      return `
        <div class="bar-row">
          <div><strong>${label}</strong> — ${pct}%</div>
          <div class="bar-track"><div class="bar-fill" style="width: ${pct}%"></div></div>
        </div>
      `;
    })
    .join("");
}

function renderComparison(container, resultsByMode, taskKey) {
  container.innerHTML = Object.entries(resultsByMode)
    .map(([mode, payload]) => {
      const heading = mode === "lora" ? "LoRA Adapters" : "Full Saved Model";
      return `
        <div style="margin-bottom: 1.25rem;">
          <h3>${heading}</h3>
          ${barsHtml(payload[taskKey])}
        </div>
      `;
    })
    .join("");
}

async function runPrediction() {
  errorEl.textContent = "";
  const lyrics = lyricsEl.value.trim();
  if (!lyrics) {
    errorEl.textContent = "Please enter some lyrics first.";
    return;
  }

  predictBtn.disabled = true;
  predictBtn.textContent = "Predicting...";

  try {
    const res = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        lyrics,
        backend: backendEl.value,
      }),
    });

    const contentType = res.headers.get("content-type") || "";
    if (!contentType.includes("application/json")) {
      const rawText = await res.text();
      throw new Error(`Expected JSON, got ${res.status}: ${rawText.slice(0, 120)}`);
    }

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || `Request failed with status ${res.status}`);
    }

    const summaryParts = Object.entries(data.results).map(([mode, payload]) => {
      const tag = mode === "lora" ? "LoRA" : "Full";
      return `<strong>${tag}:</strong> ${payload.top_genre.label} (${(payload.top_genre.score * 100).toFixed(1)}%) | ${payload.top_decade.label} (${(payload.top_decade.score * 100).toFixed(1)}%)`;
    });

    summaryEl.innerHTML = `<p>Device: <code>${data.device}</code> — ${summaryParts.join(" &nbsp;||&nbsp; ")}</p>`;
    renderComparison(genreEl, data.results, "genres");
    renderComparison(decadeEl, data.results, "decades");
  } catch (err) {
    errorEl.textContent = err.message;
  } finally {
    predictBtn.disabled = false;
    predictBtn.textContent = "Predict";
  }
}

predictBtn.addEventListener("click", runPrediction);
clearBtn.addEventListener("click", () => {
  lyricsEl.value = "";
  summaryEl.innerHTML = "";
  errorEl.textContent = "";
  genreEl.innerHTML = "";
  decadeEl.innerHTML = "";
});

document.querySelectorAll(".sample").forEach((btn) => {
  btn.addEventListener("click", () => {
    lyricsEl.value = btn.dataset.text;
    runPrediction();
  });
});


document.body.onload = () => {
    document.getElementById("sample1").dataset.text = `Yo, yo (I got it made)
Diesel in the house
Picked up the special lyric
Those who don't like it (I got it made)
Who cares?
Ha-ha-ha-ha-ha-ha (I got it made)
Ahhh
Nice

Shaq's your idol, your highest title
Numero uno
I'm not a Puerto Rican but I speak like Vito Bruno
So understand, I got the gift of hoop
And it's a blessing, so listen to the lyrics I shoot
I talk sense condensed into the form of a rhyme
Yo, I'm not me I mean but I'm in my prime time
I'm kinda young, with this man style maturity
Big Jerome and uncle Mike handled security
I feel good when my joint is played
To put it short, Shaq's got it made`;
    document.getElementById("sample2").dataset.text = `A scrub is a guy that thinks he's fly
And is also known as a buster
Always talkin' about what he wants
And just sits on his broke ass
So, no

I don't want your number, no.
I don't want to give you mine and, no,
I don't want to meet you nowhere, no.
I don't want none of your time and, no,

I don't want no scrub
A scrub is a guy that can't get no love from me
Hanging out the passenger side
Of his best friend's ride
Trying to holler at me
I don't want no scrub
A scrub is a guy that can't get no love from me
Hanging out the passenger side
Of his best friend's ride
Trying to holler at me

But a scrub is checkin' me
But his game is kinda weak
And I know that he cannot approach me
'Cause I'm lookin' like class and he's lookin' like trash
Can't get with a dead-beat ass
So, no

I don't want your number, no.
I don't want to give you mine and, no,
I don't want to meet you nowhere, no.
I don't want none of your time, no.

If you don't have a car and you're walking
Oh yes, son, I'm talking to you
If you live at home with your mamma
Oh yes, son, I'm talking to you, baby
If you have a shorty but you don't show love
Oh yes, son, I'm talking to you
Wanna get with me with no money
Oh no, I don't want, no, oh

No scrub
No scrub, no, no
No scrub, no, no, no, no, no
No scrub, no, no
No`;
    document.getElementById("sample3").dataset.text = `This is my story
You are my song
All day, all night
I will sing of your faithfulness
This is my story
You are my song
All day, all night
I will sing of your faithfulness
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
This is my story
(You are) You are my song
(Can you look at Jesus and tell him)
All day, all night
I will sing of your faithfulness
(Eih, This is my story)
This is my story
You are my song
All day, all night
I will sing (oh-oh, of your) of your faithfulness
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
(Say that again, this is my story)
This is my story
(You are my song) You are my song
(All day, all night) All day, all night
I will sing of your faithfulness
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
(Eih, from my spirit)
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
Halle Halle Halle Lu Yah
Halle Halle Halle Lu Yah
You are worthy of my worship
Worthy of my praise
(Halle halle halle halle)
Halle Halle Halle Lu Yah
(Halle halle halle halle)
Halle Halle Halle Lu Yah
You are worthy of my worship
Worthy of my praise
(Halle halle halle halle)
Halle Halle Halle Lu Yah
(Halle halle halle halle)
Halle Halle Halle Lu Yah
You are worthy of my worship
Worthy of my praise
(Halle halle halle halle eh eh)
Halle Halle Halle Lu Yah
(Halle halle halle halle eh eh)
Halle Halle Halle Lu Yah
You are worthy of my worship
Worthy of my praise
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
(Halle halle halle)
Halle Halle eh eh eh
(Halle halle halle)
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
(Halle halle eh eh eh)
Halle Halle eh eh eh
(Halle halle eh eh eh)
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
(Halle halle halle)
Halle Halle eh eh eh
(Speaks in tongues)
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
From my spirit
To my soul
Until my voice
Re-echoes
You are worthy of my worship
Worthy of my praise
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
(Let's go)
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
(Now can you shout it)
La la la la la la la
(Lift it up)
La la la la la la la
You are worthy of my worship
Worthy of my praise
La la la la la la la la la
La la la la la la la
You are worthy of my worship
(Asher)
Worthy of my praise
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
(When you wake up in the morning)
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
Halle Halle eh eh eh
(Asher)
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
(Say Halle Halle eh eh eh)
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
(One more time, say Halle Halle eh eh eh)
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
La la la la la la la
La la la la la la la
You are worthy of my worship (Can you just)
(Become a child before him) Worthy of my praise
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my chant
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my chant
La la la la la la la
La la la la la la la
You are worthy of my worship
Worthy of my praise
Halle Halle eh eh eh
Halle eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
(If you are looking for how heaven will be)
Halle Halle, Halle Halle
(I introduce to you, this is how it is)
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
(It's an endless flow of worship)
Halle Halle eh eh eh
(When I see my lover, I will dance for Him)
Halle Halle eh eh eh
(When I see my lover, I will sing for Him)
Halle Halle, Halle Halle
Halle Halle, Halle Halle
Halle Halle eh eh eh
Halle Halle eh eh eh
Halle Halle eh eh eh`;
}