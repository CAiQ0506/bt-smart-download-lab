"""Replace report formula text with editable Office Math (OMML), preserving figures.

Usage: python tools/format_native_equations.py INPUT.docx OUTPUT.docx
Only document.xml and settings.xml are changed; no equation is rendered to an image.
"""
import argparse
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
M = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
NS = {'w': W, 'm': M}
WIDTH = 9412


def node(tag, *children, **attrs):
    prefix, local = tag.split(':')
    ns = W if prefix == 'w' else M
    result = E.Element('{' + ns + '}' + local)
    for key, value in attrs.items():
        result.set('{' + ns + '}' + key, str(value))
    result.extend(children)
    return result


def props(size=24):
    return node('w:rPr', node('w:rFonts', ascii='宋体', hAnsi='宋体', eastAsia='宋体', cs='宋体'),
                node('w:color', val='000000'), node('w:sz', val=size), node('w:szCs', val=size))


def r(text, upright=False):
    t = node('m:t')
    t.text = str(text)
    t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    return node('m:r', node('m:rPr', node('m:sty', val='p' if upright else 'i')), props(), t)


def text_run(text):
    t = node('w:t')
    t.text = str(text)
    t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    return node('w:r', props(), t)


def control():
    return node('m:ctrlPr', props())


def expression(*parts):
    return [r(p) if isinstance(p, str) else p for p in parts]


def sub(base, index):
    return node('m:sSub', node('m:sSubPr', control()), node('m:e', *expression(base)),
                node('m:sub', *expression(index)))


def sup(base, index):
    return node('m:sSup', node('m:sSupPr', control()), node('m:e', *expression(base)),
                node('m:sup', *expression(index)))


def fraction(numerator, denominator):
    return node('m:f', node('m:fPr', node('m:type', val='bar'), control()),
                node('m:num', node('m:argPr', node('m:argSz', val='0')), *numerator),
                node('m:den', node('m:argPr', node('m:argSz', val='0')), *denominator))


def delimit(parts, left='(', right=')'):
    return node('m:d', node('m:dPr', node('m:begChr', val=left), node('m:endChr', val=right),
                           node('m:grow', val='1'), control()), node('m:e', *parts))


def accent(base, char):
    return node('m:acc', node('m:accPr', node('m:chr', val=char), control()), node('m:e', *expression(base)))


def function(name, parts, left='(', right=')'):
    return node('m:func', node('m:funcPr', control()), node('m:fName', r(name, True)),
                node('m:e', delimit(parts, left, right)))


def hat_g():
    return sub(accent('G', '\u0302'), 'a')


def value_q(time):
    return expression(sub('Q', r(time, time == '0')), delimit(expression('a')))


def equations():
    maximum = node('m:limLow', node('m:limLowPr', control()), node('m:e', r('max', True)),
                   node('m:lim', *expression('b', r('∈', True), 'A')))
    # G tilde denotes measured median throughput, not a model prediction.
    g_a = expression(accent('G', '\u0303'), delimit(expression('a')))
    g_b = expression(accent('G', '\u0303'), delimit(expression('b')))
    candidate = function('min', expression('a', r('∈', True), 'A', r(' | ', True),
                         *g_a, r(' ≥ 0.95 ', True), maximum, *g_b), '{', '}')
    window = function('min', expression(r('16, ', True), function('max', expression(
        r('4, 4 + ', True), delimit(expression(fraction(expression('v', 'τ'), expression(r('16384', True)))), '⌈', '⌉')))), '{', '}')
    sigma_symbol = r('∑', True)
    sigma_symbol.find('w:rPr/w:sz', NS).set('{' + W + '}val', '32')
    sigma = node('m:limLow', node('m:limLowPr', control()), node('m:e', sigma_symbol),
                 node('m:lim', *expression('i', r('∈', True), 'U')))
    return [
        expression('G', r(' = ', True), fraction(expression(sub('B', 'v')),
                   expression(sup(r('2', True), r('20', True)), 'Δt')), r('  (MiB/s)', True)),
        expression(sup('a', r('∗', True)), r(' = ', True), candidate),
        expression(*value_q('t+1'), r(' = 0.65 ', True), *value_q('t'), r(' + 0.35 ', True),
                   sub('r', 't'), delimit(expression('a'))),
        expression(r('[', True), 's', r(', ', True), 'e', r(') ∩ [', True), 'b', r(', ', True), 'd',
                   r(') ≠ ∅ ⇔ ', True), 'e', r(' > ', True), 's', r(' ∧ ', True), 'd', r(' > ', True),
                   's', r(' ∧ ', True), 'b', r(' < ', True), 'e'),
        expression('W', r(' = ', True), window),
        expression('G', r(' ≤ ', True), function('min', expression('B', r(', ', True), sigma, sub('c', 'i'), r(', ', True), 'C'), '{', '}')),
        expression(hat_g(), r(' = ', True), sub('f', 'θ'), delimit(expression(sub('x', 'a')))),
        expression(*value_q('0'), r(' = ', True), sup(r('2', True), r('20', True)), hat_g()),
    ]


def equation_paragraph(parts, number):
    # Center tab positions the equation itself; right tab anchors its number.
    # No layout table, image, text box or hard-coded whitespace is used.
    pr = node('w:pPr', node('w:keepNext'), node('w:keepLines'),
              node('w:tabs', node('w:tab', val='center', pos=WIDTH // 2), node('w:tab', val='right', pos=WIDTH)),
              node('w:snapToGrid', val='0'),
              node('w:spacing', before='40', after='60', line='240', lineRule='auto'),
              node('w:ind', left='0', right='0', firstLine='0'), node('w:jc', val='left'),
              props())
    return node('w:p', pr, node('w:r', props(), node('w:tab')), node('m:oMath', *parts),
                node('w:r', props(), node('w:tab')), text_run(f'({number})'))


def write_prose(paragraph, *parts):
    pr = paragraph.find('w:pPr', NS)
    for child in list(paragraph):
        if child is not pr:
            paragraph.remove(child)
    for part in parts:
        paragraph.append(text_run(part) if isinstance(part, str) else node('m:oMath', part))


def format_report(source, output):
    with ZipFile(source) as archive:
        members = [(info, archive.read(info.filename)) for info in archive.infolist()]
    data = dict((info.filename, raw) for info, raw in members)
    root = E.fromstring(data['word/document.xml'])
    if root.xpath('//m:oMath', namespaces=NS):
        raise ValueError('This report already contains native equations; use the preserved pre-edit source')
    body = root.find('w:body', NS)
    paragraphs = body.findall('w:p', NS)

    def find(prefix):
        matches = [p for p in paragraphs if ''.join(p.xpath('.//w:t/text()', namespaces=NS)).startswith(prefix)]
        if len(matches) != 1:
            raise ValueError(f'Expected one formula anchor: {prefix!r}; got {len(matches)}')
        return matches[0]

    anchors = ['G = 已核验', '候选推荐值 =', 'Q(t+1,a) =', '文件区间 [s, e)', '窗口 W =',
               'G <= min(', '预测吞吐 = MLP(']
    formulas = equations()
    for index, anchor in enumerate(anchors):
        old = find(anchor)
        body.replace(old, equation_paragraph(formulas[index], index + 1))
        if index == 6:
            native_first = next(p for p in body.findall('w:p', NS)
                                if ''.join(p.xpath('w:r/w:t/text()', namespaces=NS)) == '(7)')
            native_first.addnext(equation_paragraph(formulas[7], 8))

    write_prose(find('“最佳”首先应有可检验的目标。'),
        '“最佳”首先应有可检验的目标。下载端以内容正确、任务可完成为前提，比较全量耗时、目标块完成时间和资源开销；上传端比较核验后的有效载荷速率。式（1）中，',
        sub('B', 'v'), ' 为核验字节数，', r('Δt'),
        ' 为观察秒数。失败轮次不能作为成功下载耗时，尚未完成的目标也不能填零；缺测、失败与数值零应分别标注。')
    write_prose(find('95% 是本研究'), '式（2）中，', r('A'), ' 为升序候选集合，',
        node('m:box', node('m:e', accent('G', '\u0303'), delimit(expression('a')))),
        ' 为对应吞吐中位数。0.95 是减少边际资源浪费的工程容差，不代表全局最优。报告同时保留最快档和资源推荐档，供吞吐、内存或 CPU 预算变化时重新选择。推荐值相同也有意义，不人为制造差异。')
    old = find('EWMA 保留历史信息')
    write_prose(old, '式（3）中，', node('m:box', node('m:e', *value_q('t'))), ' 为动作 ', r('a'),
        ' 的历史收益估计，', sub('r', 't'),
        ' 为新观测。首次观测直接赋值，避免把未观测动作误当作零性能。EWMA 以 0.35 的权重纳入新样本，环境变化时连续更新可逐步覆盖旧估计。0.35 是工程参数，未经过完整扫描证明普遍最好。')
    old = find('半开区间能够避免')
    write_prose(old, '式（4）中，', r('[s,e)'), ' 为文件区间，', r('[b,d)'), ' 为有效请求区间，且 ',
        r('b<d'),
        '。半开区间排除相邻边界的假重叠；零长度文件不抬高旁边块的权重，空查询直接返回默认权重。这些边界可脱离网络独立测试，体现了纯函数的作用。')
    old = find('切片层的决策目标是')
    write_prose(old,
        '切片层让已选块持续取得数据并尽快校验。实现优先补齐已开始的块，按低偏移连续请求。式（5）以观测字节速率 ', r('v'),
        ' 和响应时间 ', r('τ'),
        ' 计算在途窗口，单切片为 16384 字节，窗口限制为 4 至 16 个。它调节等待与缓存，不改变种子的哈希边界。')
    old = find('从容量约束看，长期稳定吞吐')
    write_prose(old, '长期稳定吞吐受总发送预算、已授权接收端容量之和、执行层处理能力共同限制。式（6）中，',
        r('B'), ' 为本机预算，', r('U'), ' 为授权 Peer 集合，', sub('c', 'i'),
        ' 为接收端容量，', r('C'),
        ' 为执行层可处理速率，统一采用 MiB/s。该上界解释吞吐平台的来源，不能直接推出最优名额。')
    old = find('训练显式实现前向传播')
    write_prose(old, '式（7）以候选特征 ', sub('x', 'a'), ' 预测吞吐，式（8）将其换算为字节速率初始化收益。真实传输后沿用式（3）更新，再由 ε-greedy 选择下一档。训练显式实现前向、反向传播与 Adam，并以有限差分核对梯度。权重导出为 JSON，推理只依赖标准库。C 端只接受合法、升序、不重复的候选及有限非负先验；SMART_NEURAL_PRIOR 和 SMART_STATE 分别记录先验接入及实际运行档位。')

    settings = E.fromstring(data['word/settings.xml'])
    math = settings.find('m:mathPr', NS)
    if math is None:
        math = node('m:mathPr')
        after = settings.find('w:themeFontLang', NS)
        if after is not None:
            settings.insert(settings.index(after), math)
        else:
            settings.append(math)
    for child in list(math):
        math.remove(child)
    math.extend([node('m:mathFont', val='宋体'), node('m:smallFrac', val='0'),
                 node('m:dispDef', val='1'), node('m:naryLim', val='undOvr')])
    changed = {'word/document.xml': E.tostring(root, encoding='UTF-8', xml_declaration=True, standalone=True),
               'word/settings.xml': E.tostring(settings, encoding='UTF-8', xml_declaration=True, standalone=True)}
    output = Path(output)
    output.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(output, 'w') as archive:
        for info, raw in members:
            archive.writestr(info, changed.get(info.filename, raw))
    return {'display_equations': 8, 'native_math_objects': len(root.xpath('//m:oMath', namespaces=NS)),
            'representation': 'Editable Office Math (OMML)', 'output': str(output)}


if __name__ == '__main__':
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(format_report(args.input, args.output), ensure_ascii=False))
