import React, { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Alert, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import { api } from '../api/client';
import type { HazerTheme } from '../theme/themes';

type Field = { key: string; label: string; hint?: string; kind?: 'number' | 'list' | 'multiline' };
const definitions: Record<string, { title: string; fields: Field[] }> = {
  groups: { title: 'گروه‌ها', fields: [
    {key:'name',label:'نام گروه'}, {key:'platform',label:'پلتفرم دسکتاپ (روبیکا یا شاد)',hint:'روبیکا'},
    {key:'external_id',label:'شناسه بیرونی (اختیاری)'}, {key:'notes',label:'توضیحات',kind:'multiline'}
  ]},
  polls: { title: 'نظرسنجی‌ها', fields: [
    {key:'title',label:'عنوان نظرسنجی'}, {key:'group_id',label:'شناسه گروه (اختیاری)',kind:'number'},
    {key:'options',label:'گزینه‌ها با ویرگول جدا شوند',kind:'list'}, {key:'status',label:'وضعیت',hint:'pending'},
    {key:'notes',label:'توضیحات',kind:'multiline'}
  ]},
  schedules: { title: 'زمان‌بندی', fields: [
    {key:'title',label:'عنوان برنامه'}, {key:'group_id',label:'شناسه گروه (اختیاری)',kind:'number'},
    {key:'day_of_week',label:'روز هفته (۰ شنبه تا ۶ جمعه)',kind:'number'},
    {key:'start_time',label:'شروع',hint:'08:00'}, {key:'end_time',label:'پایان',hint:'09:00'}
  ]},
  rules: { title: 'قوانین کلیدواژه', fields: [
    {key:'title',label:'نام قانون'}, {key:'group_id',label:'شناسه گروه (اختیاری)',kind:'number'}, {key:'include_keywords',label:'کلیدواژه‌های مجاز با ویرگول',kind:'list'},
    {key:'exclude_keywords',label:'کلیدواژه‌های ممنوع با ویرگول',kind:'list'}, {key:'mode',label:'حالت (manual / auto)',hint:'manual'}
  ]},
  logs: { title: 'گزارش رویدادها', fields: [
    {key:'event',label:'رویداد'}, {key:'details',label:'جزئیات',kind:'multiline'}, {key:'level',label:'سطح (info / warning / error)',hint:'info'}
  ]}
};

export default function ResourceManager({ resource, theme }: { resource: string; theme: HazerTheme }) {
  const definition = definitions[resource] ?? definitions.groups;
  const [rows, setRows] = useState<any[]>([]);
  const [values, setValues] = useState<Record<string,string>>({});
  const [editing, setEditing] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sampleText, setSampleText] = useState('');
  const [evaluation, setEvaluation] = useState<any>(null);
  const [enabled, setEnabled] = useState(true);

  const load = useCallback(async () => {
    setBusy(true); setError('');
    try { setRows(await api.list(resource)); }
    catch (e) { setError(e instanceof Error ? e.message : 'دریافت اطلاعات ناموفق بود'); }
    finally { setBusy(false); }
  }, [resource]);

  useEffect(() => { setValues({}); setEditing(null); load(); }, [load]);

  const reset = () => { setValues({}); setEditing(null); setEnabled(true); };
  const evaluate = async () => {
    const rule = rows.find(row => row.enabled !== false);
    if (!rule) { Alert.alert('قانونی وجود ندارد', 'ابتدا یک قانون فعال ثبت کنید.'); return; }
    try { setEvaluation(await api.evaluateRule(rule.id, sampleText)); }
    catch (e) { Alert.alert('خطا', e instanceof Error ? e.message : 'آزمایش قانون ناموفق بود'); }
  };
  const save = async () => {
    const data: Record<string, any> = {};
    for (const field of definition.fields) {
      const raw = values[field.key] ?? '';
      if (field.kind === 'number') {
        if (field.key === 'day_of_week') data[field.key] = raw.trim() ? Number(raw) : 0;
        else if (raw.trim()) data[field.key] = Number(raw);
      }
      else if (field.kind === 'list') data[field.key] = raw.split(/[,،;]+/).map(x => x.trim()).filter(Boolean);
      else data[field.key] = raw.trim() || (field.key === 'platform' ? 'روبیکا' : field.key === 'start_time' ? '08:00' : field.key === 'end_time' ? '09:00' : field.key === 'mode' ? 'manual' : field.key === 'status' ? 'pending' : '');
    }
    if (['groups','schedules','rules'].includes(resource)) data.enabled = enabled;
    if (resource === 'polls') data.options = data.options || [];
    try {
      setBusy(true);
      if (editing) await api.update(resource, editing, data);
      else await api.create(resource, data);
      reset(); await load();
    } catch (e) { Alert.alert('خطا', e instanceof Error ? e.message : 'ذخیره انجام نشد'); }
    finally { setBusy(false); }
  };

  const startEdit = (row: any) => {
    const next: Record<string,string> = {};
    for (const field of definition.fields) {
      const value = row[field.key];
      next[field.key] = Array.isArray(value) ? value.join(', ') : value == null ? '' : String(value);
    }
    setValues(next); setEnabled(row.enabled !== false); setEditing(row.id);
  };

  const remove = (id: number) => Alert.alert('حذف مورد', 'از حذف این مورد مطمئن هستید؟', [
    {text:'انصراف',style:'cancel'}, {text:'حذف',style:'destructive',onPress:async()=>{
      try { await api.remove(resource,id); await load(); } catch(e) { Alert.alert('خطا', e instanceof Error ? e.message : 'حذف ناموفق بود'); }
    }}
  ]);

  return (
    <ScrollView contentContainerStyle={styles.wrap} keyboardShouldPersistTaps="handled">
      <Text style={[styles.heading,{color:theme.text}]}>{definition.title}</Text>
      <Text style={[styles.sub,{color:theme.muted}]}>اطلاعات این بخش به حساب کاربری شما متصل است.</Text>
      <View style={[styles.form,{backgroundColor:theme.surface,borderColor:theme.border}]}>
        <Text style={[styles.formTitle,{color:theme.text}]}>{editing ? 'ویرایش مورد' : 'افزودن مورد جدید'}</Text>
        {definition.fields.map(field => (
          <View key={field.key} style={styles.field}>
            <Text style={[styles.label,{color:theme.text}]}>{field.label}</Text>
            <TextInput
              value={values[field.key] ?? ''}
              onChangeText={value=>setValues(prev=>({...prev,[field.key]:value}))}
              placeholder={field.hint || 'وارد کنید'}
              placeholderTextColor={theme.muted}
              keyboardType={field.kind==='number'?'numeric':'default'}
              multiline={field.kind==='multiline'}
              textAlign="right"
              style={[styles.input,{color:theme.text,borderColor:theme.border,backgroundColor:theme.background,minHeight:field.kind==='multiline'?78:48}]}
            />
          </View>
        ))}
        {['groups','schedules','rules'].includes(resource) && <View style={styles.toggleRow}><Text style={[styles.label,{color:theme.text,marginBottom:0}]}>فعال باشد</Text><Switch value={enabled} onValueChange={setEnabled} trackColor={{false:theme.border,true:theme.primary}} thumbColor="#FFFFFF"/></View>}
        <View style={styles.actions}>
          <Pressable onPress={save} disabled={busy} style={[styles.primary,{backgroundColor:theme.primary}]}><Text style={styles.primaryText}>{busy?'در حال ذخیره…':editing?'ذخیره تغییرات':'افزودن'}</Text></Pressable>
          {editing !== null && <Pressable onPress={reset} style={[styles.secondary,{borderColor:theme.border}]}><Text style={{color:theme.text}}>لغو</Text></Pressable>}
        </View>
      </View>
      {resource === 'rules' && <View style={[styles.form,{backgroundColor:theme.surface,borderColor:theme.border}]}>
        <Text style={[styles.formTitle,{color:theme.text}]}>آزمایش قانون کلیدواژه</Text>
        <TextInput value={sampleText} onChangeText={setSampleText} placeholder="متن نمونه را وارد کنید…" placeholderTextColor={theme.muted} multiline textAlign="right" style={[styles.input,{color:theme.text,borderColor:theme.border,backgroundColor:theme.background,minHeight:70}]}/>
        <Pressable onPress={evaluate} style={[styles.primary,{backgroundColor:theme.primary,marginTop:10}]}><Text style={styles.primaryText}>بررسی متن</Text></Pressable>
        {evaluation && <Text style={{color:evaluation.eligible?theme.accent:'#F87171',textAlign:'right',marginTop:12,fontSize:12}}>{evaluation.decision==='excluded'?'رد شد؛ کلیدواژه ممنوع پیدا شد.':evaluation.decision==='needs_confirmation'?'منطبق است؛ نیازمند تأیید دستی.':evaluation.decision==='eligible'?'با قانون خودکار منطبق است.':'هیچ کلیدواژه مجازی پیدا نشد.'}{"\\n"}این آزمایش هیچ اقدامی انجام نمی‌دهد.</Text>}
      </View>}
      <View style={styles.listHead}>
        <Text style={[styles.formTitle,{color:theme.text}]}>موارد ثبت‌شده ({rows.length})</Text>
        <Pressable onPress={load}><Text style={{color:theme.accent}}>به‌روزرسانی</Text></Pressable>
      </View>
      {busy && rows.length===0 ? <ActivityIndicator color={theme.accent}/> : null}
      {error ? <Text style={{color:'#F87171',textAlign:'right',marginVertical:8}}>{error}</Text> : null}
      {rows.map(row=>(
        <View key={row.id} style={[styles.item,{backgroundColor:theme.surface,borderColor:theme.border}]}>
          <Text style={[styles.itemTitle,{color:theme.text}]}>{row.title || row.name || row.event || `مورد ${row.id}`}</Text><Text style={[styles.itemMeta,{color:theme.accent}]}>شناسه: {row.id}</Text>
          <Text style={[styles.itemMeta,{color:theme.muted}]}>{row.details || row.notes || (row.created_at ? new Date(row.created_at).toLocaleString('fa-IR') : '')}</Text>
          <View style={styles.itemActions}>
            <Pressable onPress={()=>startEdit(row)} style={[styles.smallButton,{borderColor:theme.border}]}><Text style={{color:theme.accent}}>ویرایش</Text></Pressable>
            <Pressable onPress={()=>remove(row.id)} style={[styles.smallButton,{borderColor:'#7F1D1D'}]}><Text style={{color:'#F87171'}}>حذف</Text></Pressable>
          </View>
        </View>
      ))}
      {!busy && rows.length===0 && !error ? <Text style={[styles.empty,{color:theme.muted}]}>هنوز موردی ثبت نشده است.</Text> : null}
    </ScrollView>
  );
}

const styles=StyleSheet.create({
 wrap:{padding:18,paddingBottom:40},heading:{fontSize:23,fontWeight:'900',textAlign:'right'},sub:{fontSize:12,textAlign:'right',marginTop:6,marginBottom:16},
 form:{borderWidth:1,borderRadius:18,padding:15,marginBottom:22},formTitle:{fontSize:15,fontWeight:'800',textAlign:'right',marginBottom:12},
 field:{marginBottom:12},label:{fontSize:12,textAlign:'right',marginBottom:6,fontWeight:'600'},
 input:{borderWidth:1,borderRadius:12,paddingHorizontal:12,paddingVertical:10,fontSize:13},
 toggleRow:{flexDirection:'row-reverse',alignItems:'center',justifyContent:'space-between',paddingVertical:8},actions:{flexDirection:'row-reverse',gap:9,marginTop:4},primary:{minHeight:46,minWidth:100,borderRadius:12,alignItems:'center',justifyContent:'center',paddingHorizontal:18},primaryText:{color:'#fff',fontWeight:'800'},secondary:{minHeight:46,borderWidth:1,borderRadius:12,alignItems:'center',justifyContent:'center',paddingHorizontal:16},
 listHead:{flexDirection:'row-reverse',justifyContent:'space-between',alignItems:'center',marginBottom:12},item:{borderWidth:1,borderRadius:14,padding:14,marginBottom:9},itemTitle:{fontSize:14,fontWeight:'800',textAlign:'right'},itemMeta:{fontSize:11,textAlign:'right',marginTop:5,lineHeight:19},itemActions:{flexDirection:'row-reverse',gap:8,marginTop:12},smallButton:{minHeight:38,borderWidth:1,borderRadius:10,justifyContent:'center',alignItems:'center',paddingHorizontal:14},empty:{textAlign:'center',padding:22,fontSize:12}
});
