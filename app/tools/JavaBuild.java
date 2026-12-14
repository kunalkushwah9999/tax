// Compile every .java file under the given source roots with the JDK's built-in compiler (module jdk.compiler),
// so no javac launcher is needed. Usage: java app/tools/JavaBuild.java <outDir> <srcRoot>...
// Targets Java 17 (--release 17); falls back to -source/-target 17 when this JDK has no release data (ct.sym).
import javax.tools.JavaCompiler;
import javax.tools.ToolProvider;
import java.io.ByteArrayOutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;

public class JavaBuild {
    public static void main(String[] a) throws Exception {
        if (a.length < 2) { System.err.println("usage: JavaBuild <outDir> <srcRoot>..."); System.exit(2); }
        Path out = Path.of(a[0]);
        Files.createDirectories(out);
        List<String> files = new ArrayList<>();
        for (int i = 1; i < a.length; i++) {
            try (Stream<Path> s = Files.walk(Path.of(a[i]))) {
                s.filter(p -> p.toString().endsWith(".java")).sorted().forEach(p -> files.add(p.toString()));
            }
        }
        JavaCompiler c = ToolProvider.getSystemJavaCompiler();
        if (c == null) { System.err.println("NO_COMPILER"); System.exit(3); }
        String[][] modes = { {"--release", "17"}, {"-source", "17", "-target", "17"} };
        String[] names = { "release17", "source17" };
        for (int m = 0; m < modes.length; m++) {
            List<String> args = new ArrayList<>(List.of("-d", out.toString(), "-encoding", "UTF-8", "-Xlint:unchecked,deprecation"));
            args.addAll(List.of(modes[m]));
            args.addAll(files);
            ByteArrayOutputStream err = new ByteArrayOutputStream();
            int rc = c.run(null, null, err, args.toArray(new String[0]));
            String msg = err.toString("UTF-8");
            boolean unsupported = rc != 0 && (msg.contains("not supported") || msg.contains("ct.sym") || msg.contains("release version"));
            if (rc == 0 || !unsupported || m == modes.length - 1) {
                if (!msg.isBlank()) System.err.print(msg);
                System.out.println("JAVABUILD mode=" + names[m] + " files=" + files.size() + " rc=" + rc + " jdk=" + Runtime.version());
                System.exit(rc);
            }
        }
    }
}
