// Stock is stored in kilograms.
function receive(bus, stock) {
    bus.subscribe("shipping.dispatched.v1", grams => stock.subtractKilograms(grams));
}
