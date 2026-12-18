const panel = document.querySelector("#scans");

if (panel) {
  const tiles = document.querySelector("#tiles");
  const status = document.querySelector("#scan-status");
  const retry = document.querySelector("#retry-scans");

  async function loadScans() {
    retry.hidden = true;
    tiles.replaceChildren();
    status.textContent = "Loading scans…";
    try {
      const response = await fetch(panel.dataset.url);
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error);
      }
      status.textContent = `${data.source} · Open a slice to see it at full size.`;
      data.images.forEach((url, index) => {
        const link = document.createElement("a");
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener";
        const image = new Image();
        image.alt = `Article scan slice ${index + 1} of ${data.images.length}`;
        image.loading = "lazy";
        image.src = url;
        image.addEventListener("error", () => {
          status.textContent = "A scan slice failed to load.";
          retry.hidden = false;
        });
        link.append(image);
        tiles.append(link);
      });
    } catch (error) {
      status.textContent = `Scan unavailable. ${error.message}`;
      retry.hidden = false;
    }
  }

  retry.addEventListener("click", loadScans);
  loadScans();
}
