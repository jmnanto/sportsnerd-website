const input = document.querySelector("#team-query");
if (input) {
  const control = input.closest(".team-search-control");
  const teams = Array.from(document.querySelectorAll("[data-team]"));
  const groups = document.querySelectorAll(".team-search-group");
  const status = control.querySelector("[role=status]");
  function filter() {
    const words = input.value.trim().toLowerCase().split(/\s+/);
    let matches = 0;
    for (const team of teams) {
      team.hidden = !words.every(word => team.dataset.team.toLowerCase().includes(word));
      if (!team.hidden) matches += 1;
    }
    for (const group of groups) group.hidden = !group.querySelector("li:not([hidden])");
    status.textContent = matches ? `${matches} published ${matches === 1 ? "team page" : "team pages"}` : "No published pages match that search.";
  }
  control.hidden = false;
  input.addEventListener("input", filter);
  filter();
}
