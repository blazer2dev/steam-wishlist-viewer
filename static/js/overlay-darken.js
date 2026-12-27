function enableOverlay() {
    let overlay = document.querySelector(".overlay");
    overlay.style.display = "block";
}

function applyDeals(batch) {
    for (const update of batch.content.querySelectorAll("[data-id]")) {
        const card = document.getElementById("game-" + update.dataset.id);
        card.querySelector(".deal_details").replaceWith(update.firstElementChild);
    }
    batch.remove();
}

window.addEventListener("pageshow", () => {
    document.querySelector(".overlay").style.display = "none";
});

function retryArtwork(image) {
    if (image.dataset.fallback && image.src !== image.dataset.fallback) {
        image.src = image.dataset.fallback;
        delete image.dataset.fallback;
    }
    else {
        image.onerror = null;
        image.src = "/static/na.png";
    }
}
