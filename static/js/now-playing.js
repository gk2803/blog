<script>
async function updateNowPlaying() {
    const element = document.getElementById("now-playing");

    try {
        const response = await fetch(
            "https://api.listenbrainz.org/1/user/rqd3/playing-now"
        );

        if (!response.ok) {
            throw new Error("API unavailable");
        }

        const data = await response.json();
        const track = data.payload.listens[0];

        if (data.payload.playing_now && track) {
            const meta = track.track_metadata;

            element.textContent =
                `♫ Currently listening to: ${meta.artist_name} — ${meta.track_name}`;
        } else {
            element.textContent = "Not currently listening.";
        }

    } catch (error) {
        element.textContent = "Listening status unavailable.";
    }
}

// Fetch immediately when the page loads.
updateNowPlaying();

// Refresh every 30 seconds.
setInterval(updateNowPlaying, 30000);
</script>
