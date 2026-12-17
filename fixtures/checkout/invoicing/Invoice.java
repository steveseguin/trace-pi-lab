package shop;

public record Invoice(int goods, int delivery) {
    public int total() {
        return goods + delivery;
    }
}
