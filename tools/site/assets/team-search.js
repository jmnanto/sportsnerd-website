for (const directory of document.querySelectorAll(".team-search")) {
  const control = directory.querySelector(".team-search-control");
  const input = control.querySelector("input");
  const clear = control.querySelector("button");
  const teams = directory.querySelectorAll("[data-team]");
  const groups = directory.querySelectorAll(".team-search-group");
  const browse = directory.querySelector(".browse-teams");
  const status = control.querySelector("[role=status]");

  function filter() {
    if (browse) browse.open = !!input.value.trim();
    const words = input.value.trim().toLowerCase().split(/\s+/);
    let matches = 0;
    for (const team of teams) {
      team.hidden = !words.every(word => team.dataset.team.toLowerCase().includes(word));
      if (!team.hidden) matches += 1;
    }
    for (const group of groups) group.hidden = !group.querySelector("li:not([hidden])");
    status.textContent = matches
      ? `${matches} published ${matches === 1 ? "team page" : "team pages"}`
      : "No published pages match that search.";
  }

  input.addEventListener("input", filter);
  clear.addEventListener("click", () => {
    input.value = "";
    filter();
    input.focus();
  });
  control.hidden = false;
  filter();
}
