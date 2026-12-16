const calculator = document.querySelector("#true-shooting");
const inputs = [...calculator.querySelectorAll("input")];
const result = calculator.querySelector("output");
const percentage = new Intl.NumberFormat("en-US", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });

calculator.querySelector("button").disabled = false;
calculator.addEventListener("input", () => {
  for (const field of inputs) field.removeAttribute("aria-invalid");
  result.textContent = "Calculate to update the result.";
});
calculator.addEventListener("submit", (event) => {
  event.preventDefault();
  const invalid = inputs.find(field => !field.validity.valid || !Number.isSafeInteger(field.valueAsNumber));
  if (invalid) {
    invalid.setAttribute("aria-invalid", "true");
    result.textContent = "Enter a whole number of zero or more in each field.";
    invalid.focus();
    return;
  }
  const [points, fieldGoals, freeThrows] = inputs.map(field => field.valueAsNumber);
  const attempts = fieldGoals + 0.44 * freeThrows;
  if (attempts === 0) {
    result.textContent = "True shooting percentage is undefined without a field goal or free throw attempt.";
  } else if (points > 3 * fieldGoals + freeThrows) {
    result.textContent = "Points exceed the maximum possible from these attempts. Check the totals.";
  } else {
    result.textContent = percentage.format(points / (2 * attempts)) + " true shooting";
  }
});
