// Runs Direct File's original Fact Graph on saved returns and writes every fact's result.
// Not part of Ledgerline's runtime: it exists to produce reference answers for our tests.
// Copy into direct-file/fact-graph-scala/jvm/src/main/scala/ and run with
//   sbt "factGraphJVM/runMain DumpFacts <dictionary dir> <scenario dir> <output dir>"
import gov.irs.factgraph.{FactDictionary, Graph}
import gov.irs.factgraph.definitions.FactDictionaryConfigElement
import gov.irs.factgraph.definitions.fact.*
import gov.irs.factgraph.definitions.meta.MetaConfigTrait
import gov.irs.factgraph.monads.Result
import gov.irs.factgraph.persisters.InMemoryPersister
import java.io.File
import java.nio.file.{Files, Paths}
import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.{Element, Node}

object DumpFacts:
  private def kids(e: Element): Seq[Element] =
    val n = e.getChildNodes
    (0 until n.getLength).map(n.item).collect { case c: Element => c }

  private def options(e: Element, skip: Set[String] = Set.empty): Seq[OptionConfigTrait] =
    val a = e.getAttributes
    val attrs = (0 until a.getLength).map(a.item).map(x => (x.getNodeName, x.getNodeValue.strip))
    val n = e.getChildNodes
    val text = (0 until n.getLength).map(n.item)
      .filter(c => c.getNodeType == Node.TEXT_NODE || c.getNodeType == Node.CDATA_SECTION_NODE)
      .map(_.getNodeValue).lastOption.getOrElse("").strip
    val all = if text.nonEmpty then attrs :+ ("value", text) else attrs
    CommonOptionConfigTraits.create(all.filterNot(x => skip(x._1)))

  private def comp(e: Element): CompNodeConfigTrait =
    CompNodeConfigElement(e.getNodeName, kids(e).map(comp).toList, options(e).toList)

  private def single(fact: Element, name: String): Option[CompNodeConfigTrait] =
    kids(fact).find(_.getNodeName == name).flatMap(kids(_).headOption).map(comp)

  private def writable(fact: Element): Option[WritableConfigTrait] =
    kids(fact).find(_.getNodeName == "Writable").map { w =>
      val (limits, types) = kids(w).partition(_.getNodeName == "Limit")
      val t = types.head
      val lims = limits.map { l =>
        new LimitConfigTrait:
          def operation = l.getAttribute("type")
          def level = if l.getAttribute("level") == "Warn" then LimitLevel.Warn else LimitLevel.Error
          def node = comp(kids(l).head)
      }
      val alias = Option(t.getAttribute("collection")).filter(_.nonEmpty)
      WritableConfigElement(t.getNodeName, options(t, Set("collection")), lims, alias)
    }

  private def show(r: Result[Any]): String =
    val v = r.value.map(_.toString.replace("\t", " ").replace("\n", " ")).getOrElse("")
    s"${if r.hasValue then 1 else 0}\t${if r.complete then 1 else 0}\t$v"

  def main(args: Array[String]): Unit =
    val Array(dictDir, scenDir, outDir) = args
    val dbf = DocumentBuilderFactory.newInstance()
    val facts = new File(dictDir).listFiles.filter(_.getName.endsWith(".xml")).sortBy(_.getName).flatMap { f =>
      val root = dbf.newDocumentBuilder().parse(f).getDocumentElement
      kids(root).filter(_.getNodeName == "Facts").flatMap(kids).filter(_.getNodeName == "Fact").map { fact =>
        FactConfigElement(fact.getAttribute("path"), writable(fact), single(fact, "Derived"),
          single(fact, "Placeholder"))
      }
    }
    val meta = new MetaConfigTrait { def version = "ty2024" }
    val dictionary = FactDictionary.fromConfig(FactDictionaryConfigElement(meta, facts.toList))
    val paths = dictionary.getPaths().map(_.toString).toSeq.sorted
    Files.createDirectories(Paths.get(outDir))
    for f <- new File(scenDir).listFiles.filter(_.getName.endsWith(".json")).sortBy(_.getName) do
      val json = ujson.read(Files.readString(f.toPath))("facts")
      val graph = Graph(dictionary, InMemoryPersister(ujson.write(json)))
      val sb = new StringBuilder
      for p <- paths do
        val line =
          try
            val vect = graph.getVect(p)
            val items = vect.toVector.map(show).mkString("\t|\t")
            s"$p\t${vect.length.getOrElse(-1)}\t$items"
          catch case e: Throwable => s"$p\tERROR\t${e.getClass.getSimpleName}"
        sb.append(line).append("\n")
      Files.writeString(Paths.get(outDir, f.getName.replace(".json", ".tsv")), sb.toString)
      println(s"dumped ${f.getName}")
