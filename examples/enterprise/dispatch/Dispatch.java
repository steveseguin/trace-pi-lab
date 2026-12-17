class Dispatch {
    // Delivery events report package weight in grams.
    void ship(long grams) {
        publish("shipping.dispatched.v1", grams);
    }
    void publish(String topic, long value) { }
}
