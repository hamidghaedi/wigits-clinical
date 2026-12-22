import java.io.File;
import htsjdk.variant.vcf.VCFFileReader;
import htsjdk.variant.variantcontext.Genotype;
import htsjdk.variant.variantcontext.VariantContext;
import com.hartwig.hmftools.common.variant.CommonVcfTags;
import org.broadinstitute.hellbender.utils.bwa.BwaMemIndex;
import org.broadinstitute.hellbender.utils.bwa.BwaMemAligner;
import java.util.List;
public class EsveeGenotypeRuntimeTest {
    public static void main(String[] args) throws Exception {
        int rows=0, samples=0;
        try (VCFFileReader reader=new VCFFileReader(new File(args[0]),false)) {
            for (VariantContext v: reader) {
                rows++;
                for (Genotype g:v.getGenotypes()) {
                    samples++;
                    CommonVcfTags.getGenotypeAttributeAsInt(g,"VF",0);
                    g.getExtendedAttributes().put("REF",3);
                    g.getExtendedAttributes().put("REFPAIR",4);
                    if (CommonVcfTags.getGenotypeAttributeAsInt(g,"REF",0)!=3 ||
                        CommonVcfTags.getGenotypeAttributeAsInt(g,"REFPAIR",0)!=4)
                        throw new AssertionError("Integer attribute roundtrip failed");
                }
            }
        }
        System.out.println("PASS raw VCF genotype parsing/integer roundtrip: records="+rows+" genotypes="+samples);
        if (args.length>1) {
            try (BwaMemIndex index=new BwaMemIndex(args[1]); BwaMemAligner aligner=new BwaMemAligner(index)) {
                String read="GCTACTGACCGTATGCTGACCTAGGATCGTACAGTCGACTGACTAGTCGCTAGCTACGTAGCTGACTGATCGATGCTAGTCAGTACGATCGTAGCATCGATGC";
                aligner.alignSeqs(List.of(read.getBytes()));
                System.out.println("PASS native BWA index load/alignment with unchanged image JNI library");
            }
        }
    }
}
