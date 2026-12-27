function enableOverlay() {
    let overlay = document.querySelector(".overlay");
    overlay.style.display = "block";
}

function applyDeals(batch) {
    for (const offer of batch.content.querySelectorAll("a")) {
        const card = document.getElementById("game-" + offer.dataset.id);
        card.href = offer.href;
        card.title = offer.title;
        card.querySelector(".deal_prices").replaceWith(offer.querySelector(".deal_prices"));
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
