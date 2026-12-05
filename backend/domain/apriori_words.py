"""Find rule-book cooccurrences by Apriori pruning of unsupported subsets."""
from itertools import combinations
from math import ceil


def rules(passages, focal):
    baskets=[set(row["words"]) for row in passages]
    minimum=max(2,ceil(.25*len(baskets)))
    terms=sorted(set().union(*baskets))

    def support(item):
        return sum(item<=basket for basket in baskets)

    level={frozenset([term]):support({term}) for term in terms}
    level={item:n for item,n in level.items() if n>=minimum}
    frequency=dict(level)
    for size in (2,3):
        candidates={a|b for a,b in combinations(level,2) if len(a|b)==size}
        tested={}
        for item in candidates:
            if all(frozenset(subset) in level for subset in combinations(item,size-1)):
                count=support(item)
                if count>=minimum:
                    tested[item]=count
        level=tested
        frequency.update(tested)
    antecedent=frequency.get(frozenset([focal]))
    output=[]
    for item,count in frequency.items():
        if focal in item and len(item)>1 and count/antecedent>=.50:
            output.append({"secondary":sorted(item-{focal}),"count":count,"support":round(count/len(baskets),6),
                           "confidence":round(count/antecedent,6)})
    return sorted(output,key=lambda row:(-row["confidence"],-row["support"],row["secondary"]))
