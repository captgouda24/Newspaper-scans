
cd /tmp/claude-0/s/621309755768/scratchpad/universe/marc
for S in Kansas Nebraska Iowa Ohio Michigan Missouri Illinois Indiana Wisconsin Minnesota; do
  curl -s "https://chronam-bib.s3.amazonaws.com/?list-type=2&max-keys=1000&prefix=worldcat_titles/bulk7/ndnp_${S}_" | grep -o '<Key>[^<]*</Key>' | sed 's/<\/\?Key>//g' > keys_$S.txt
  n=0; while read k; do f=$(basename $k); [ -s $f ] || { curl -sf --retry 5 --retry-all-errors -o $f "https://chronam-bib.s3.amazonaws.com/$k" || rm -f $f; }; n=$((n+1)); done < keys_$S.txt
  echo "$S $n $(wc -l < keys_$S.txt)"
done
echo DONE
