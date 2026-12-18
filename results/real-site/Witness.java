import java.util.*;
import org.apache.commons.lang3.time.DateUtils;
class Witness {
  static Calendar time(int y,int m,int d,int hour,int min) {
    Calendar c = Calendar.getInstance(TimeZone.getTimeZone("UTC"), Locale.ROOT);
    c.clear(); c.set(y, m-1, d, hour, min); return c;
  }
  public static void main(String[] args) {
    Calendar a = time(2024,2,29,1,30);
    Calendar b = time(2024,3,1,1,30);
    System.out.println(DateUtils.isSameLocalTime(a,time(2024,2,29,13,30)));
    System.out.println(DateUtils.isSameLocalTime(a,time(2024,2,29,1,30)));
    System.out.println(DateUtils.isSameLocalTime(a,b));
    System.out.println(DateUtils.isSameDay(time(2025,1,2,0,0),time(2025,2,1,0,0)));
  }
}
