export const musicLibrary = `<details class="music-library"><summary>Music library</summary>
  <div class="stack">
    <p class="helptext">Add audio you have permission to use. For Apple Music India, Viralo picks the highest charting song in your library and uses an original score if there’s no match.</p>
    <button type="button" class="quiet" data-load-chart>Browse Apple Music India chart</button>
    <label class="field" data-chart-field hidden>Match the next file to a chart song<select data-song></select></label>
    <label class="field">Add a music file (up to 32 MB)<input type="file" data-music-file accept=".mp3,.m4a,.aac,.wav,.flac,.ogg"></label>
    <small data-music-status role="status"></small>
  </div></details>`;

async function musicRequest(url, options) {
  const response = await fetch(url, {cache: "no-store", ...options});
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Could not open the music library.");
  return data;
}

export function bindMusicLibrary(form, saved) {
  const choices = form.elements.soundtrack;
  const status = form.querySelector("[data-music-status]");
  const chartButton = form.querySelector("[data-load-chart]");
  const chartSelect = form.querySelector("[data-song]");
  const picker = form.querySelector("[data-music-file]");
  const submit = form.querySelector('button.primary');

  function addTrack(track) {
    const label = [track.title, track.artist].filter(Boolean).join(" — ");
    const option = Array.from(choices.options).find(item => item.value === track.id);
    if (option) option.text = label;
    else choices.add(new Option(label, track.id));
  }
  if (/^[a-f0-9]{64}$/.test(saved)) choices.add(new Option("Saved music file", saved, false, true));
  musicRequest("/api/soundtracks").then(({tracks}) => tracks.forEach(addTrack))
    .catch(error => {status.textContent = error.message;});

  chartButton.onclick = async () => {
    chartButton.disabled = true;
    status.textContent = "Checking the Apple Music India chart…";
    try {
      const {chart} = await musicRequest("/api/soundtracks?chart=1");
      chartSelect.replaceChildren(new Option("Use file title and artist", ""));
      for (const song of chart) {
        chartSelect.add(new Option(`#${song.rank} · ${song.title} — ${song.artist}`, song.id));
      }
      form.querySelector("[data-chart-field]").hidden = !chart.length;
      status.textContent = chart.length ? "" : "The chart is unavailable. You can still add your own music.";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      chartButton.disabled = false;
    }
  };

  picker.onchange = async () => {
    const file = picker.files[0];
    if (!file) return;
    if (file.size > 32 * 1024 * 1024 || !file.size) {
      status.textContent = "Choose a non-empty audio file up to 32 MB.";
      picker.value = "";
      return;
    }
    submit.disabled = picker.disabled = true;
    status.textContent = "Preparing music…";
    try {
      const query = new URLSearchParams({filename: file.name});
      if (chartSelect.value) query.set("chart", chartSelect.value);
      const track = await musicRequest("/api/soundtracks?" + query, {
        method: "POST", headers: {"Content-Type":"application/octet-stream"}, body: file,
      });
      addTrack(track);
      choices.value = track.id;
      form.elements.music.checked = true;
      status.textContent = "Track selected. Save preferences to use it in your next project.";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      picker.value = "";
      submit.disabled = picker.disabled = false;
    }
  };
}
