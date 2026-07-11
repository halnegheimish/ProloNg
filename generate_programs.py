from collections import deque
from statistics import mean
import random 
import string 
import numpy as np
import copy
import json
import os
from tqdm import tqdm 

RULE_T = "{}:- {}."
PRED_T = "{}({})"
VARS="XYZ"

class TreeTooBigError(Exception):
    pass

def sample_sym(used_set: set[str], max_length: int =1) -> str: 
    # Rejection sampling: generate and check
    #used https://en.wikibooks.org/wiki/Prolog/Built-in_predicates as reference for reserved symbols
    PROLOG_RESERVED= ['in', 'nl', 'true', 'fail', 'call', 'assert', 'op', 'is', 'var', 'atom',
    'integer', 'float', 'atomic', 'compound', 'nonvar', 'number', 'arg', 'functor', 'clause', 'retract',
    'abolish', 'asserta', 'assertz', 'findall', 'bagof', 'setof', 'member', 'append', 'open', 'close',
    'read', 'write', 'writeq', 'once', 'repeat', 'halt',  'sin', 'cos', 'exp', 'log', 'sqrt', 'atan']
    
    while True:
        # Pick a random length between 1 and max_length
        length = random.randint(1, max_length)
        
        # Generate a random string of the requested length
        candidate = ''.join(random.choices(string.ascii_lowercase, k=length))
        
        # If it's not in our used set, accept 
        if (candidate not in used_set) and (candidate not in PROLOG_RESERVED):
            return candidate


def sample_poisson(max_val):
    while True:
        # lam=2.5 ensures 2 is the mode
        val = np.random.poisson(2.5)
        if 1 <= val <= max_val:
            return val

def replace_args(pred, dict_map):
    pred= copy.deepcopy(pred)
    pred.args= [dict_map[arg] for arg in pred.args]
    return pred

#####################################
class Literal:
    pred: str #predicate name
    args: list[str] #predicate args, variables or consts
    neg: bool =False #whether a literal is negated

    def __init__(self, pred: str, args: list[str], neg: bool=False):
        self.pred=pred
        self.args=args
        self.neg= neg

    def get_arity(self) -> int:
        return len(self.args)

    def __str__(self) -> str:
        prefix= "\+ " if self.neg else ""
        return prefix+PRED_T.format(self.pred, ", ".join(self.args))
    
    def __repr__(self):
        return self.__str__()
    
    def get_vars(self) -> set[str]:
        return set([x for x in self.args if is_var(x)])
#####################################

#a term is a variable if it starts with a capital letter or underscore     
def is_var(arg1: str) -> bool:
    return arg1[0].isupper() or arg1[0]=='_'

#####################################

class Rule: 
    head: Literal
    body: list[Literal]

    def __init__(self, head: Literal, body:list[Literal]):
        self.head=head
        self.body=body
    
    #all vars in the head appear in the body
    def is_valid(self) -> (bool, set[str]):
        head_vars= self.head.get_vars()
        body_vars= set()
        for lit in self.body:
            body_vars= body_vars | lit.get_vars()
        delta = head_vars - body_vars #existential vars
        return (len(delta)==0, delta)

    #get all vars that appear in the rule
    def get_vars(self) -> set[str]:
        vs= self.head.get_vars()
        for lit in self.body:
            vs = vs | lit.get_vars()
        return vs  
    
    def __str__(self) -> str:
        return RULE_T.format(self.head, ", ".join(map(str, self.body)))
    
    def __repr__(self):
        return self.__str__()
#####################################

def rules_to_text(rules: list[Rule]) -> list[str]:
    return [str(r) for r in rules]


def facts_to_text(facts: list[Literal]) -> list[str]:
    return [f"{f}." for f in facts]


def context_to_text(rules: list[Rule], facts: list[Literal]) -> str:
    return "\n".join(rules_to_text(rules) + facts_to_text(facts))

def clean_target_str(target) -> str:
    t = str(target).strip()
    if t.endswith("."):
        t = t[:-1].strip()
    return t

####################################

class Context:
    max_len_sym: int=3

    def __init__(self, target: Literal, max_depth: int, max_breadth: int, num_consts: int):
       
        self.max_nodes=sum([26**i for i in range(1,self.max_len_sym+1)]) - 50 #maximum nodes determined by the maximum unique symbols
        self.node_count = 0

        self.rules: list[Rule]=[]
        self.facts: list[Literal]=[]
        self.trace: list[Literal]=[]

        self.preds_u: set[str] = set() #used predicates
        self.consts_u: set[str]= set() #used constants

        self.max_breadth: int =max_breadth
        self.max_depth: int =max_depth

        self.pos_target: Literal= target
        
        #sample consts with len num_consts
        self.preds_u.add(target.pred)
        self.consts_u.update(target.args)

        rules, facts, trace, shape = self.generate_rule(target, max_depth, sample_poisson(max_breadth))

        self.shape =shape
        self.rules.extend(rules)
        self.facts.extend(facts)
        self.trace.extend(trace)

        self.neg_target: Literal
        self.missing_fact: Literal= None
        self.neg_target, self.missing_fact, neg_facts = self.add_neg_target(self.pos_target, self.facts)
        self.facts.extend(neg_facts)

        random.shuffle(self.facts) 
        random.shuffle(self.rules)
        

    #takes a ground literal and returns a variable version
    def _literal_with_vars(
    self,
    literal: Literal,
    const2var: dict[str, str]) -> Literal:
        literal_v = copy.deepcopy(literal)
        literal_v.args = [const2var[arg] for arg in literal.args]
        return literal_v

    
    def _sample_positive_literal_from_consts(
    self,
    consts: list[str],
    preds_u: set[str],
    num_args: int | None = None) -> Literal:
        pred = sample_sym(preds_u, self.max_len_sym)
        preds_u.add(pred)

        if num_args is None:
            num_args = random.randint(1, len(consts))

        args = random.sample(consts, num_args)

        return Literal(pred, args, False)
    
    def generate_rule(
            self,
            head: Literal,
            depth_N: int,
            breadth_M: int,
            preds_u: set[str] | None = None,
        ) -> tuple[list[Rule], list[Literal], list[Literal], str]:

            rules: list[Rule] = []
            facts: list[Literal] = []
            trace: list[Literal] = [head]

            if preds_u is None:
                preds_u = self.preds_u

            self.node_count += 1
            if self.node_count > self.max_nodes:
                raise TreeTooBigError(
                    f"Program exceeded maximum allowed nodes, {self.node_count}"
                )

            U = head.args

            const2var: dict[str, str] = {}
            var2const: dict[str, str] = {}

            for i in range(len(U)):
                const2var[U[i]] = VARS[i]
                var2const[VARS[i]] = U[i]

            head_v = self._literal_with_vars(head, const2var)

            if depth_N == 0:
                facts.append(head)
                shape = f"L{len(head.args)}"
                return rules, facts, trace, shape

            bodies: list[Literal] = []
            child_shapes: list[str] = []

            for i in range(breadth_M):

                l = self._sample_positive_literal_from_consts(U, preds_u)

                breadth_choice = sample_poisson(self.max_breadth)

                if i == 0:
                    child_depth = depth_N - 1
                else:
                    child_depth = random.randint(0, depth_N - 1)

                child_rules, child_facts, child_trace, child_shape = self.generate_rule(
                    l,
                    child_depth,
                    breadth_choice,
                )

                rules.extend(child_rules)
                facts.extend(child_facts)
                trace.extend(child_trace)

                bodies.append(self._literal_with_vars(l, const2var))
                child_shapes.append(child_shape)

            random.shuffle(bodies)

            temp_rule = Rule(head_v, bodies)
            is_valid, missing_vars = temp_rule.is_valid()

            if not is_valid:

                missing_consts = [var2const[arg] for arg in missing_vars]

                l = self._sample_positive_literal_from_consts(
                    missing_consts,
                    preds_u,
                    num_args=len(missing_consts),
                )

                breadth_choice = sample_poisson(self.max_breadth)
                depth_choice = random.randint(0, depth_N - 1)

                child_rules, child_facts, child_trace, child_shape = self.generate_rule(
                    l,
                    depth_choice,
                    breadth_choice,
                )

                rules.extend(child_rules)
                facts.extend(child_facts)
                trace.extend(child_trace)

                l_v = copy.deepcopy(l)
                l_v.args = missing_vars
                bodies.append(l_v)

                child_shapes.append(child_shape)

            new_rule = Rule(head_v, bodies)
            rules.append(new_rule)

            # Body order is irrelevant, so sort the child shapes.
            # This preserves multiplicity because child_shapes is a list, not a set.
            shape = f"A{len(head.args)}(" + ",".join(sorted(child_shapes)) + ")"

            return rules, facts, trace, shape
   
    def add_neg_target(
        self,
        pos_target: Literal,
        facts: list[Literal],
        consts_u: set[str] | None = None ,
        ) -> tuple[Literal, Literal, list[Literal]]:
        """
        Returns:
            neg_target: the remapped negative target
            missing_fact: the original fact that was intentionally broken,
                or neg_target if there were no facts
            neg_facts: generated negative-support facts

        """
        if consts_u is None:
            consts_u = self.consts_u
        new_consts:dict[str, str] = {}

        U = pos_target.args
        for old_const in U:
            c= sample_sym(consts_u, self.max_len_sym)
            new_consts[old_const]=c
            consts_u.add(c)

        neg_target= replace_args(pos_target, new_consts)

        N = len(facts)

        if N > 0:
            neg_facts = [replace_args(fact, new_consts) for fact in facts]
            mutate_idx = random.randint(0, N-1) #can only remove all of them if it depends on one fact
            
            fact_to_mutate = neg_facts[mutate_idx]
            missing_fact= copy.deepcopy(fact_to_mutate)

            # Generate a "poison" constant that the proof chain isn't looking for
            poison_const = sample_sym(consts_u, self.max_len_sym)
            consts_u.add(poison_const)

            arg_idx = random.randint(0, len(fact_to_mutate.args) - 1)
            fact_to_mutate.args[arg_idx] = poison_const

                
            return (neg_target, missing_fact, neg_facts)

        #if there is only one or no facts, there's nothing to add to in support of a negative fact 
        return (neg_target, neg_target, [])
   
    def to_text(self) -> str:
        # Format the individual items
        rules = [str(r) for r in self.rules]
        facts = [f"{f}." for f in self.facts]
        
        # Combine the lists and join everything with a newline
        # This naturally prevents extra blank lines if one list is empty
        return "\n".join(rules + facts)

    def generate_metadata(self) -> str:
        """
        Generates a JSON string containing evaluation metadata, statistics, 
        and the explanation (trace) for the target query.
        """
        breadths=[len(r.body) for r in self.rules]
        # Basic Statistics
        stats = {
            "num_rules": len(self.rules),
            "num_facts": len(self.facts),
            "num_consts": len(self.consts_u),
            "num_preds": len(self.preds_u),
            # Calculate actual max breadth used in generation
            "avg_breadth": mean(breadths) if self.rules else 0,
            "max_breadth": max(breadths) if self.rules else 0,
            "set_depth":self.max_depth,
            "set_breadth":self.max_breadth,
        }

        # Assemble the Object
        metadata = {
            "pos_target": self.pos_target,
            "neg_target": self.neg_target,
            "missing_fact": self.missing_fact,
            "ctx_str": self.to_text(),
            "facts": self.facts,
            "rules": self.rules,
            "stats": stats,
            
        }

        return json.dumps(metadata, indent=2, default=str)

#####################################
def make_base_record(ctx: Context, base_id: str, depth: int, max_breadth: int) -> dict:
    base_ctx_str = context_to_text(ctx.rules, ctx.facts)
    breadths = [len(r.body) for r in ctx.rules]

    return {
        "base_id": base_id,
        "base_shape": ctx.shape,
        "generation_config": {
            "depth": depth,
            "max_breadth": max_breadth,
            "target_arity": len(ctx.pos_target.args),
        },
        "targets": {
            "positive": str(ctx.pos_target),
            "negative": str(ctx.neg_target),
            "missing_fact_for_negative": str(ctx.missing_fact),
        },
        "base_context": {
            "rules": rules_to_text(ctx.rules),
            "facts": facts_to_text(ctx.facts),
            "ctx_str": base_ctx_str,
        },
        "base_stats": {
            "num_base_rules": len(ctx.rules),
            "num_base_facts": len(ctx.facts),
            "num_base_consts": len(ctx.consts_u),
            "num_base_preds": len(ctx.preds_u),
            "avg_breadth": mean(breadths) if ctx.rules else 0,
            "max_breadth": max(breadths) if ctx.rules else 0,
            "set_depth": ctx.max_depth,
            "set_breadth": ctx.max_breadth,
            "node_count": ctx.node_count,
        },
       }


def make_flat_rows(base_record: dict) -> list[dict]:
    base_id = base_record["base_id"]
    targets = base_record["targets"]
    base_stats = base_record["base_stats"]
    generation_config = base_record["generation_config"]
    base_shape= base_record['base_shape']
    ctx_str = base_record["base_context"]["ctx_str"]

    pos_target = clean_target_str(targets["positive"])
    neg_target = clean_target_str(targets["negative"])

    rows = []

    for target_kind, target, label in [
        ("positive", pos_target, True),
        ("negative", neg_target, False),
    ]:
        rows.append({
            "example_id": f"{base_id}_{target_kind}",
            "base_id": base_id,

            "depth": generation_config["depth"],
            "set_breadth": generation_config["max_breadth"],
            "target_arity": generation_config["target_arity"],

            "target_kind": target_kind,
            "query": f"?- {target}.",
            "label": label,
            "ctx_str": ctx_str,
            "base_shape": base_shape,

            "pos_target": targets["positive"],
            "neg_target": targets["negative"],
            "missing_fact_for_negative": targets["missing_fact_for_negative"],

            "num_rules": base_record["base_stats"]["num_base_rules"],
            "num_facts": base_record["base_stats"]["num_base_facts"],

        })

    return rows


def generate_prolog_dataset(
    base_dir="prolog_dataset", 
    max_target_depth=22, 
    examples_per_depth=100, 
    max_breadth=4,
    min_target_depth=0,
    depth_step=2,
):
    """
    dataset_flat.jsonl:
        One row per query per variant.
        This is the eval-facing file.
    """
    os.makedirs(base_dir, exist_ok=True)

    flat_path = os.path.join(base_dir, "dataset_flat.jsonl")

    with open(flat_path, "w", encoding="utf-8") as flat_f:

        for depth in range(min_target_depth, max_target_depth + 1, depth_step):
            print(f"\n🚀 Generating {examples_per_depth} examples for Depth {depth}...")

            pbar = tqdm(total=examples_per_depth, desc=f"Depth {depth}")
            successful_count = 0

            while successful_count < examples_per_depth:
                try:
                    used_syms = set()

                    target_pred = sample_sym(used_syms, max_length=3)
                    used_syms.add(target_pred)

                    target_args = [
                        sample_sym(used_syms, max_length=3)
                        for _ in range(random.randint(1, 2))
                    ]
                    used_syms.update(target_args)

                    target = Literal(target_pred, target_args, neg=False)

                    ctx = Context(
                        target,
                        max_depth=depth,
                        max_breadth=max_breadth,
                        num_consts=10,
                    )

                    base_id = f"d{depth}_p{successful_count}"

                    base_record = make_base_record(
                        ctx=ctx,
                        base_id=base_id,
                        depth=depth,
                        max_breadth=max_breadth,
                    )


                    for flat_row in make_flat_rows(base_record):
                        flat_f.write(json.dumps(flat_row) + "\n")


                    successful_count += 1
                    pbar.update(1)

                except Exception as e:
                    print(f"Failed on generation {successful_count} at depth {depth}: {e}")
                    continue

            pbar.close()

    print(f"✅ Flat dataset saved to: {flat_path}")

# To run it:
if __name__ == "__main__":
   
    generate_prolog_dataset(
        examples_per_depth=100,
        min_target_depth=0,
        max_target_depth=22,
        depth_step=2,
        base_dir="prolong_evals_0_22_test",
    )