const form = document.querySelector("#effective-field-goal");
const fields = [...form.querySelectorAll("input")];
const result = form.querySelector("output");
const format = new Intl.NumberFormat("en-US", {style:"percent",minimumFractionDigits:1,maximumFractionDigits:1});

form.querySelector("button").disabled = false;
form.addEventListener("input", () => {
  for (const field of fields) field.removeAttribute("aria-invalid");
  result.textContent = "Calculate to update the result.";
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const invalid = fields.find(field => !field.validity.valid || !Number.isSafeInteger(field.valueAsNumber));
  if (invalid) {
    invalid.setAttribute("aria-invalid", "true");
    result.textContent = "Enter a whole number of zero or more in each field.";
    invalid.focus();
    return;
  }
  const [made, attempted, threes] = fields.map(field => field.valueAsNumber);
  if (threes > made || made > attempted) {
    result.textContent = "Three-pointers made cannot exceed field goals made, and makes cannot exceed attempts.";
  } else if (attempted === 0) {
    result.textContent = "Effective field goal percentage is undefined without a field-goal attempt.";
  } else {
    result.textContent = format.format((made + 0.5 * threes) / attempted) + " effective field goal percentage";
  }
});
