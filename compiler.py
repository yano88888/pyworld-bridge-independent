"""Translate an explicitly limited Python subset to data; never execute the source."""
import ast
import json
from pathlib import Path
import sys

ACTIONS = set("""chat title wait place_block fill_blocks give_item teleport spawn_mob set_score add_score reset_score
set_time set_weather run_command set_health apply_effect set_actionbar set_subtitle play_sound add_experience
add_tag remove_tag set_game_mode set_difficulty set_game_rule remember_blocks restore_blocks heal clear_effect build_blueprint build_shape watch_region unwatch_region""".split())
VALUES = set("""get_time get_score player_name player_health player_x player_y player_z is_sneaking item_count
event_data get_position get_dimension block_at has_tag count_mobs str int float bool len abs min max round range sum enumerate sorted game_tick random_int in_region list_builds list_regions command_names try_command script_api script_api_names""".split())
EVENTS = set("run run_join join break place interact_block interval kill hurt item_use mob_kill button respawn enter_region leave_region interact_entity dimension_change script_event".split())
OPS = {cls: name for cls, name in zip(
    (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow, ast.Eq, ast.NotEq, ast.Is, ast.IsNot, ast.Lt,
     ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn, ast.And, ast.Or, ast.Not, ast.UAdd, ast.USub),
    ("+", "-", "*", "/", "//", "%", "**", "==", "!=", "is", "is not", "<", "<=", ">", ">=", "in", "not in", "and", "or", "not", "+u", "-u"))}
IDENT = set("""__builtins__ __name__ __file__ on_event""".split())


def compile_script(source: str):
    if len(source.encode("utf-8")) > 50_000:
        raise ValueError("コードが50 KBを超えています。")
    tree = ast.parse(source)
    if sum(1 for _ in ast.walk(tree)) > 5000:
        raise ValueError("コードが複雑すぎます。")
    definitions = {}
    entries = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            if node.name in definitions or node.name in ACTIONS | VALUES | IDENT:
                raise ValueError(f"{node.lineno}行: 関数名が重複または予約済みです。")
            definitions[node.name] = node

    def bad(n, message):
        raise ValueError(f"{n.lineno}行: {message}")

    def expr(n):
        if isinstance(n, ast.Constant):
            if type(n.value) not in (int, float, bool, str, type(None)):
                bad(n, "この値の種類は未対応です。")
            if type(n.value) in (int,float) and abs(n.value) > 1e12:
                bad(n, "数値が大きすぎます。")
            if isinstance(n.value,str) and len(n.value)>1000:
                bad(n, "文字列は1000文字までです。")
            return ["literal", n.value]
        if isinstance(n, ast.Name) and not n.id.startswith("__"):
            return ["name", n.id]
        if isinstance(n,(ast.List,ast.Tuple)):
            return ["list", [expr(x) for x in n.elts]]
        if isinstance(n,ast.Dict) and all(k is not None for k in n.keys):
            return ["map", [[expr(k), expr(v)] for k,v in zip(n.keys,n.values)]]
        if isinstance(n,ast.Subscript) and not isinstance(n.slice,ast.Slice):
            return ["index", expr(n.value), expr(n.slice)]
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:
            return ["bin", OPS[type(n.op)], expr(n.left), expr(n.right)]
        if isinstance(n,ast.UnaryOp) and type(n.op) in OPS:
            return ["unary", OPS[type(n.op)], expr(n.operand)]
        if isinstance(n,ast.BoolOp):
            return ["logic", OPS[type(n.op)], [expr(x) for x in n.values]]
        if isinstance(n,ast.Compare) and all(type(x) in OPS for x in n.ops):
            for op,left,right in zip(n.ops,[n.left,*n.comparators],n.comparators):
                if isinstance(op,(ast.Is,ast.IsNot)) and not any(isinstance(v,ast.Constant) and v.value is None for v in (left,right)):
                    bad(n,"is / is not は None の判定に使えます。値の比較は == / != を使ってください。")
            return ["compare", expr(n.left), [[OPS[type(op)],expr(v)] for op,v in zip(n.ops,n.comparators)]]
        if isinstance(n,ast.IfExp):
            return ["choice",expr(n.test),expr(n.body),expr(n.orelse)]
        if isinstance(n,ast.JoinedStr):
            parts=[]
            for item in n.values:
                if isinstance(item,ast.Constant): parts.append(expr(item))
                elif item.conversion==-1 and item.format_spec is None: parts.append(expr(item.value))
                else: bad(n,"書式指定付きf文字列は未対応です。")
            return ["join",parts]
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {"get","append","pop","keys","values","items"}:
            if n.keywords:
                bad(n,"このメソッドは位置引数で指定します。")
            return ["method",n.func.attr,expr(n.func.value),[expr(a) for a in n.args]]
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name):
            name=n.func.id
            if name not in ACTIONS | VALUES | set(definitions):
                bad(n,f"{name} はマイクラ実行で使えません。")
            if any(k.arg is None for k in n.keywords) or len(set(k.arg for k in n.keywords)) != len(n.keywords):
                bad(n,"可変キーワードや重複引数は使えません。")
            return ["call",name,[expr(p) for p in n.args],[[k.arg,expr(k.value)] for k in n.keywords]]
        bad(n, f"{type(n).__name__} はマイクラ実行で未対応です。普通のPython実行とは別です。")

    def block(nodes, loop=False, function=False):
        code=[]
        for n in nodes:
            if isinstance(n,ast.Pass):
                continue
            if isinstance(n,ast.Expr):
                code.append(["expr",expr(n.value)])
            elif isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
                code.append(["set",n.targets[0].id,expr(n.value)])
            elif isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],(ast.Tuple,ast.List)) and all(isinstance(x,ast.Name) for x in n.targets[0].elts):
                code.append(["unpack",[x.id for x in n.targets[0].elts],expr(n.value)])
            elif isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Subscript) and not isinstance(n.targets[0].slice,ast.Slice):
                location=n.targets[0]
                code.append(["set_item",expr(location.value),expr(location.slice),expr(n.value)])
            elif isinstance(n,ast.AugAssign) and isinstance(n.target,ast.Subscript) and not isinstance(n.target.slice,ast.Slice) and type(n.op) in OPS:
                code.append(["set_item",expr(n.target.value),expr(n.target.slice),expr(n.value),OPS[type(n.op)]])
            elif isinstance(n,ast.AugAssign) and isinstance(n.target,ast.Name) and type(n.op) in OPS:
                code.append(["set",n.target.id,["bin",OPS[type(n.op)],expr(n.target),expr(n.value)]])
            elif isinstance(n,ast.If):
                code.append(["if",expr(n.test),block(n.body,loop,function),block(n.orelse,loop,function)])
            elif isinstance(n,ast.For):
                if isinstance(n.target,ast.Name):
                    target=n.target.id
                elif isinstance(n.target,(ast.Tuple,ast.List)) and all(isinstance(v,ast.Name) for v in n.target.elts):
                    target=[v.id for v in n.target.elts]
                else: bad(n,"forの受け取りには変数名を指定します。")
                code.append(["for",target,expr(n.iter),block(n.body,True,function),block(n.orelse,loop,function)])
            elif isinstance(n,ast.While):
                code.append(["while",expr(n.test),block(n.body,True,function),block(n.orelse,loop,function)])
            elif isinstance(n,ast.Return) and function:
                code.append(["return",expr(n.value) if n.value else ["literal",None]])
            elif isinstance(n,(ast.Break,ast.Continue)) and loop:
                code.append(["break" if isinstance(n,ast.Break) else "continue"])
            else:
                bad(n,f"{type(n).__name__} はこの位置で未対応です。")
            if code[-1][0] == "set_item" and len(code[-1]) == 4:
                code[-1].append(None)
            code[-1].append({"line": n.lineno})
        return code

    functions={}
    for name,n in definitions.items():
        a=n.args
        if a.vararg or a.kwarg or a.posonlyargs or a.kwonlyargs:
            bad(n,"関数の引数は通常の引数だけ使えます。")
        functions[name]={"params":[p.arg for p in a.args],"defaults":[expr(d) for d in a.defaults],"body":block(n.body,function=True)}
        for dec in n.decorator_list:
            if not (isinstance(dec,ast.Call) and isinstance(dec.func, ast.Name) and dec.func.id=="on_event" and len(dec.args)==1):
                bad(n,"イベントは @on_event(...) で指定します。")
            kind=ast.literal_eval(dec.args[0])
            if kind not in EVENTS: bad(n,"イベントに対応していません。")
            matching={"interact_entity":{"entity_type"},"script_event":{"event_id"},"enter_region":{"region"},"leave_region":{"region"},"interval":{"seconds"},"item_use":{"item"},"mob_kill":{"mob"},"button":{"x","y","z","dimension"},"break":{"block"},"place":{"block"},"interact_block":{"block"}}.get(kind,set())
            options={k.arg:ast.literal_eval(k.value) for k in dec.keywords}
            if options.keys()-matching or a.args: bad(n,"イベントの引数・関数宣言を確認してください。")
            if "region" in options and (not isinstance(options["region"],str) or not 1<=len(options["region"])<=48):
                bad(n,"region は1〜48文字のエリア名です。")
            if "block" in options and (not isinstance(options["block"],str) or not options["block"].startswith("minecraft:") or len(options["block"])>90):
                bad(n,"ブロック絞り込みは minecraft: から始まるIDです。")
            if kind=="interval" and (type(options.get("seconds",1)) not in (int,float) or not 0.05<=options.get("seconds",1)<=3600):
                bad(n,"interval は0.05〜3600秒です。")
            for event in (("run","join") if kind=="run_join" else (kind,)):
                entries.append([event,name,options])
    body=[]
    for n in tree.body:
        if isinstance(n,ast.FunctionDef):
            continue
        if isinstance(n,ast.ImportFrom) and n.level==0 and n.module in ("pyworld",) and all(x.asname is None and x.name in ACTIONS|VALUES|{"on_event"} for x in n.names):
            continue
        body.append(n)
    result={"version":1,"entry":block(body),"functions":functions,"events":entries}
    packed=json.dumps(result,ensure_ascii=True,allow_nan=False,separators=(",",":"))
    if len(packed)>36_000:
        raise ValueError("ゲームに送る命令が多すぎます（36 KB）。")
    return result


if __name__=="__main__":
    try:
        print(json.dumps(compile_script(Path(sys.argv[1]).read_text(encoding="utf-8-sig")),ensure_ascii=True,separators=(",",":")))
    except (SyntaxError,ValueError,TypeError,OSError) as exc:
        print(exc,file=sys.stderr)
        raise SystemExit(1)
