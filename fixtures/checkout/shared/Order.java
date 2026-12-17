package shop;

public record Order(String number, int units, int price) {
    public int goods() {
        return price * units;
    }

    public boolean empty() {
        return units == 0;
    }
}
