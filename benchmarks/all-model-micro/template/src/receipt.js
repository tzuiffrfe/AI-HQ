const { priceAfterDiscounts } = require("./checkout");

function formatReceipt(total, discounts = []) {
  return `$${priceAfterDiscounts(total, discounts).toFixed(2)}`;
}

module.exports = { formatReceipt };
