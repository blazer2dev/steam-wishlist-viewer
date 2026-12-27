function enableOverlay() {
    let overlay = document.querySelector(".overlay");
    overlay.style.display = "block";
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
