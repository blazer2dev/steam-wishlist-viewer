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

function enableSorting() {
    const buttons = document.querySelectorAll(".sort_controls button");
    const grid = document.querySelector(".bar");
    const cards = Array.from(grid.querySelectorAll(".deal_container"), card => ({
        card,
        position: Number(card.dataset.position),
        savings: Number(card.querySelector(".deal_details").dataset.savings)
    }));

    function sortCards(order) {
        cards.sort((a, b) => {
            if (order === "savings" && a.savings !== b.savings) {
                return b.savings - a.savings;
            }
            return a.position - b.position;
        });
        let next = null;
        for (let index = cards.length - 1; index >= 0; index--) {
            const card = cards[index].card;
            if (card.nextElementSibling !== next) {
                grid.insertBefore(card, next);
            }
            next = card;
        }
    }

    for (const button of buttons) {
        button.addEventListener("click", () => {
            for (const option of buttons) {
                option.setAttribute("aria-pressed", option === button);
            }
            sortCards(button.value);
        });
    }
    sortCards(document.querySelector('.sort_controls [aria-pressed="true"]').value);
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
